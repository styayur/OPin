import json
from datetime import timedelta
from pathlib import Path

import pytest

from crawler.continuity import Cadence, health, projection, update_cadence
from crawler.facts import Ledger
from crawler.models.opportunity import Opportunity
from crawler.pipeline import RunReport, SourceOutcome
from crawler.sources import load_registry
from tests.integration.test_facts import DAY, OLD, T
from tools.refresh import due_sources


@pytest.mark.parametrize("failure", ["timeout", "http_error:429", "http_error:503", "layout"])
def test_recover_across_cycles(failure):
    spec = next(s for s in load_registry().enabled_sources() if s.id == "cie")
    state = {"attempts": {"cie": T.isoformat()}}
    report = RunReport(
        1, "live", T.isoformat(), outcomes=[SourceOutcome("cie", requests=2, error=failure)]
    )
    for count in (1, 2, 3):
        update_cadence(state, report, [spec])
        state = json.loads(json.dumps(state))
        next_due = T + DAY * 2**count
        assert not due_sources([spec], {}, state, next_due - timedelta(seconds=1))
        assert due_sources([spec], {}, state, next_due) == [spec]
    report.outcomes = [SourceOutcome("cie", requests=2, discovered=1, unchanged=1)]
    for expected in (4, 2, 1):
        update_cadence(state, report, [spec])
        assert Cadence(**state["cadence"]["cie"]).interval(spec, [], T) == expected * DAY
    with pytest.raises(ValueError):
        Cadence(failures=-1)
    report.outcomes[0].requests = 13
    with pytest.raises(ValueError, match="budget"):
        update_cadence(state, report, [spec])


def test_report_and_urgency():
    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    held = json.loads(Path("sources/held.json").read_bytes())
    specs = load_registry().enabled_sources()
    status = health(data, data, held, held, [], specs)
    assert status["active"] > 0 and status["published"] is None
    with pytest.raises(ValueError):
        health(dict(data, items=data["items"] * 2), data, held, held, [], specs)
    spec = next(s for s in specs if s.id == "cie")
    record = Opportunity.model_validate(next(o for o in data["items"] if o["status"] == "open"))
    record.registration_deadline = T + DAY
    assert Cadence(unchanged=6).interval(spec, [record], T) == DAY
    record.status = "closed"
    assert Cadence(unchanged=6).interval(spec, [record], T) == 4 * DAY


def test_source_record_and_field_isolation(tmp_path):
    db = Ledger(tmp_path / "real.db", clock=lambda: T)
    first = OLD.model_copy(update={"item": "abc-1"})
    second = OLD.model_copy(update={"item": "abc-2"})
    third = OLD.model_copy(update={"item": "xyz-1"})
    title = third.model_copy(update={"field": "title", "rule": None, "value": "Title"})
    db.import_review([first, second, third, title], reviewer="audit", basis="source")
    facts = {(f.item, f.field): f for f in [first, second, third, title]}
    key = ("xyz-1", "eligibility")
    facts[key] = third.model_copy(update={"source_state": "conflict"})
    current, stale, queue = projection(db, facts, facts, now=T, failures={"abc"})
    assert len(current) == 4 and not stale and len(queue) == 3
    assert queue[key] == {"conflict"} and ("xyz-1", "title") not in queue
    assert current[key] == third
    current, stale, queue = projection(db, facts, facts, now=T + 6 * DAY, isolated={"xyz-1"})
    assert not current and len(stale) == 4
    assert queue[key] == {"item_conflict", "conflict", "expired"}
    db.db.close()


def test_shadow_queue_retains_last_approved_fields_until_expiry(tmp_path):
    from tools.continuity import assess
    from tools.veritas import references

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    held = json.loads(Path("sources/held.json").read_bytes())
    facts, reviewer, basis = references()
    now = max(f.verified for f in facts) + timedelta(minutes=1)
    data["generated_at"] = now.isoformat()
    db = Ledger(tmp_path / "facts.db", clock=lambda: now)
    state = dict(
        id=1, sha="test", workflow="failure", build="failure", review="skipped", published=False
    )
    source = SourceOutcome("cern", discovered=7, requests=8, egress_mode="direct").as_dict()
    batch = dict(
        started=now.isoformat(),
        finished=now.isoformat(),
        lost=[],
        missing_active=[],
        sources=[source],
    )
    try:
        db.import_review(facts, reviewer=reviewer, basis=basis)
        row = next(o for o in data["items"] if o["id"] == facts[0].item)
        row["eligibility"]["note"] = "No restrictions"
        result = assess(db, data, data, held, held, [(state, batch)], now)
        assert len(result["current"]) == 14
        assert result["review_queue"] == [
            dict(item=facts[0].item, field="eligibility", reasons=["eligibility_changed"])
        ]
        assert all(o["value"] != "No restrictions" for o in result["current"])
        assert not result["published"]
        with pytest.raises(ValueError, match="source receipt"):
            assess(
                db,
                data,
                data,
                held,
                held,
                [(state, dict(batch, expected_sources=["cern", "cie"]))],
                now,
            )
        missing = dict(batch, missing_details=[facts[0].item])
        partial = assess(db, data, data, held, held, [(state, missing)], now)
        assert partial["latest"]["cern"]["pending"] == [facts[0].item]
        assert "cern" not in partial["failed_sources"]
        assert partial["isolated_items"] == [facts[0].item]
        assert len(partial["review_queue"]) == 2
        source["error"] = True
        later = assess(db, data, data, held, held, [(state, batch)], now + 4 * DAY)
        assert not later["current"] and len(later["stale"]) == 14
        assert all(
            {"source_failure", "expired"} <= set(r["reasons"]) for r in later["review_queue"]
        )
        with pytest.raises(ValueError, match="Invalid batch"):
            assess(db, data, data, held, held, [(state, batch)] * 2, now)
    finally:
        db.db.close()


def test_shadow_requires_an_intact_archive(tmp_path):
    from tools.continuity import receipt

    (tmp_path / "run.json").write_text(
        json.dumps(
            dict(ticket=tmp_path.name, status="completed", verified={"cadence": "sha256:wrong"})
        )
    )
    (tmp_path / "cadence.zip").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="archive mismatch"):
        receipt(tmp_path)


def test_freshness_uses_registry_interval_and_never_trusts_future():
    from datetime import UTC, datetime

    from crawler.site import _freshness

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    record = Opportunity.model_validate(
        next(o for o in data["items"] if o["source"]["source_id"] == "cern")
    )
    now = datetime.now(UTC)
    record.verification.reviewed_at = now - 2 * DAY
    record.status = "open"
    record.source.health = "fresh"
    assert "Source checked" in _freshness(record)
    assert "data-recheck=" in _freshness(record)
    record.verification.reviewed_at = now - 3 * DAY
    assert "Needs confirmation" in _freshness(record)
    record.verification.reviewed_at = now + DAY
    assert "Needs confirmation" in _freshness(record)


@pytest.mark.parametrize("failure", ["network", "empty", "parser", "rejected", "exception"])
def test_partial_writes_never_escape_a_failed_source(tmp_path, monkeypatch, failure):
    from crawler import pipeline
    from crawler.storage.db import Database

    specs = list(load_registry().enabled_sources())[:3]
    bad = specs[1].id

    def collect(spec, db, **kwargs):
        with db.transaction():
            db.set_meta(spec.id, "new")
        row = SourceOutcome(spec.id, discovered=1, updated=1, requests=1)
        if spec.id == bad:
            if failure == "exception":
                raise ValueError("unexpected layout")
            if failure == "empty":
                row.discovered = 0
            if failure == "parser":
                row.parser_failures["example"] = "programme_layout"
            if failure == "network":
                row.error = "fetch_error:http_error:503"
            if failure == "rejected":
                row.rejected = 1
        return row

    monkeypatch.setattr(pipeline, "collect_source", collect)
    with Database(tmp_path / "batch.db") as db:
        db.set_meta(bad, "trusted")
        report = pipeline.run(specs, db, isolate=True, client=object())
        assert [db.get_meta(s.id) for s in specs] == ["new", "trusted", "new"]
        assert [o.rolled_back for o in report.outcomes] == [False, True, False]
        assert report.totals["updated"] == 2
        assert db.source_row(bad)["health"] == "stale"


def test_detail_receipt_cannot_claim_a_recovery_by_omission():
    from tools.continuity import check_coverage

    stamp = T.isoformat()
    batch = dict(
        started=stamp,
        finished=stamp,
        observed={"cie-x": stamp},
        expected_details=["cie-x"],
        expected_active=[],
        missing_details=[],
        missing_active=[],
    )
    assert check_coverage(batch) == {"cie-x"}
    for forged in ({}, {"cie-x": (T - DAY).isoformat()}, {"cie-y": stamp}):
        with pytest.raises(ValueError, match="Contradictory"):
            check_coverage(dict(batch, observed=forged))


def test_recovery_keeps_only_live_successful_rows():
    from tools.refresh import recovery_records

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    spec = next(s for s in load_registry().enabled_sources() if s.id == "cern")
    item = Opportunity.model_validate(next(o for o in data["items"] if o["id"].startswith("cern-")))
    before = {item.id: None}
    stamp = item.verification.reviewed_at.isoformat()
    outcome = SourceOutcome("cern", requests=2, discovered=1, egress_mode="direct")
    report = RunReport(
        1, "live", stamp, stamp, outcomes=[outcome, SourceOutcome("cie", rolled_back=True)]
    )
    args = (report, before, {item.id: item}, {"cern": spec})
    assert recovery_records(*args, set())[0]["id"] == item.id
    assert not recovery_records(*args, {item.id})
    outcome.rolled_back = True
    assert not recovery_records(*args, set())
    with pytest.raises(ValueError, match="Lost records"):
        recovery_records(report, before, {}, {"cern": spec}, set())
