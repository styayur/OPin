"""A failed job, a held discovery and a deployment have different trust boundaries."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler.extraction.fields import extract_eligibility
from crawler.health import host_holds
from crawler.pipeline import RunReport, SourceOutcome
from crawler.receipts import retry_at, transport
from crawler.record import stable_id
from crawler.sources import load_registry
from crawler.storage.db import Database
from tests.integration.test_pages import archive, run_info
from tests.test_reliability import capture, encoded
from tools import pages, refresh
from tools.bundle import digest
from tools.nexus import checked_pages

NOW = datetime(2026, 12, 30, 8, tzinfo=UTC)


def test_pku_discovery_requires_independent_review(tmp_path):
    db = Database(tmp_path / "test.db")
    try:
        refresh.restore(db, Path("docs"), load_registry().enabled_sources())
        before = {row.id for row in db.iter_opportunities(publishable_only=True)}
        # Preserve the incident identity, without mirroring the third-party notice.
        record = db.get_opportunity("pku-iie-4bfdcf465463e0b3")
        record.source.canonical_url = (
            "https://sie.pku.edu.cn/xwgg/tzgg/6d0853bea34649669c6ba1b89be51210.htm"
        )
        record.id = stable_id("pku-iie", record.source.canonical_url)
        assert record.id == "pku-iie-968bb264defeb100"
        db.upsert_opportunity(record, publishable=True, source_id="pku-iie")
        outcome = SourceOutcome("pku-iie", inserted=1)
        report = RunReport(1, "live", NOW.isoformat(), outcomes=[outcome])
        held = refresh.hold_discoveries(db, before, report)
        assert held[record.id]["reason"] == "pending_field_review"
        assert db.get_opportunity(record.id) and not db.is_publishable(record.id)
        assert outcome.quarantined == 1
        assert {o.id for o in db.iter_opportunities(publishable_only=True)} == before
        assert refresh.hold_discoveries(db, before, report) == {}
    finally:
        db.close()


def test_household_benefit_is_not_team_eligibility():
    row = extract_eligibility("博士后福利包括北京大学集体户，落户条件另行通知。")
    assert row.value.team_allowed == "unknown" and row.value.note is None
    assert extract_eligibility("接受集体报名").value.team_allowed == "yes"


def test_recovery_requires_successful_publishing(monkeypatch):
    jobs = [dict(name=n, conclusion="success") for n in ("prepare-pages", "publish-pages")]
    monkeypatch.setattr(pages, "gh", lambda *a: {"jobs": jobs})
    prior = run_info() | {"conclusion": "failure"}
    assert pages.published(prior, "main")
    jobs[1]["conclusion"] = "failure"
    assert not pages.published(prior, "main")
    assert not pages.published(prior, "codex/nexus")


def test_failed_state_recovery_cannot_fall_through_to_older_data(monkeypatch, tmp_path):
    monkeypatch.setattr(pages, "gh", lambda *a: {"workflow_runs": [run_info()]})
    monkeypatch.setattr(pages, "artifacts", lambda n: {})
    with pytest.raises(ValueError, match="Missing published"):
        pages.resume("main", Path("docs"), tmp_path / "base")


@pytest.mark.parametrize("candidate,aperture", [(False, True), (True, False), (False, False)])
def test_job_isolation(monkeypatch, tmp_path, candidate, aperture):
    monkeypatch.setattr(pages, "resume", lambda *a: None)
    raw, item = archive({"ignored": "data"})
    monkeypatch.setattr(pages, "artifacts", lambda n: {"cadence": item, "aperture-review": item})
    monkeypatch.setattr(pages, "gh", lambda *a, **kw: raw)

    def inspect(base, output, legacy, feeds):
        assert not legacy
        assert bool(feeds) is aperture and (candidate or aperture)
        raise RuntimeError("checked inputs")

    monkeypatch.setattr(pages, "assemble", inspect)
    with pytest.raises(
        RuntimeError if candidate or aperture else ValueError,
        match="checked inputs" if candidate or aperture else "Both collection",
    ):
        pages.prepare(
            Path("docs"),
            tmp_path,
            1,
            "main",
            snapshot=False,
            candidate=candidate,
            aperture=aperture,
        )
    assert not (tmp_path / "state").exists()


def test_corrupt_interrupted_or_stale_ledger(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_SHA", "3" * 40)
    key = "board-oceanx"
    job = {"id": 21, "title": "Training", "internal_job_id": None}
    receipt = capture(monkeypatch, key, [encoded({"jobs": [job], "meta": {"total": 1}})])
    now = datetime.now(UTC)
    path = tmp_path / (key + ".json")
    path.write_text(json.dumps(receipt))
    manifest = dict(build="3" * 40, run="1", receipts={key: digest(path)})
    (tmp_path / "manifest").write_text(json.dumps(manifest))
    pages.verify_batch(tmp_path, 1, now)
    with pytest.raises(ValueError, match="Stale"):
        pages.verify_batch(tmp_path, 1, now + timedelta(hours=3))
    path.write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        pages.verify_batch(tmp_path, 1, now)
    receipt["pages"].clear()
    with pytest.raises(ValueError, match="ledger"):
        checked_pages(key, receipt, now)


def test_retry_after_overrides_cadence_and_spans_host():
    later = NOW + timedelta(days=9)
    assert retry_at("777600", NOW) == later.isoformat()
    assert retry_at("Fri, 08 Jan 2027 08:00:00 GMT", NOW) == later.isoformat()
    assert retry_at("garbage", NOW) is None
    checkpoint = {
        "attempted": NOW.isoformat(),
        "retry_until": later.isoformat(),
        "error": "http_error",
    }
    config = {"feeds": {"k": ["https://example.org/path"]}, "interval_hours": 24}
    assert host_holds(config, {"k": checkpoint}, NOW)["example.org"] == (later, "k")
    assert not host_holds(config, {"k": checkpoint}, later)
    spec = next(iter(load_registry().enabled_sources()))
    assert refresh.due_sources([spec], {}, {"retry_until": {spec.id: later.isoformat()}}, NOW) == []
    meta = transport("https://example.org/a?sig=secret", 200, NOW.isoformat(), "text/html")
    assert meta["final_url"] == "https://example.org/a" and "secret" not in json.dumps(meta)
