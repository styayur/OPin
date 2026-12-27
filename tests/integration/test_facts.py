import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler.facts import Fact, Ledger, Rule, diff

T = datetime(2026, 12, 21, tzinfo=UTC)
DAY = timedelta(days=1)
RULE = Rule(dimension="nationality", meaning="restricted", value="member", evidence="members only")
OLD = Fact(
    item="a",
    field="eligibility",
    value="Members only.",
    rule=RULE,
    url="https://careers.cern/jobs/tsc-me/",
    locator="section[2]",
    excerpt="members only",
    digest="b" * 64,
    adapter="test",
    fetched=T,
    verified=T,
    valid_from=T,
    expires=T + 5 * DAY,
)


def test_change_kinds():
    def changes(**kw):
        return diff(OLD, OLD.model_copy(update=kw), T)

    assert changes(value="members   only") == {"wording"}
    assert changes(locator="new") == {"evidence_moved"}
    assert changes(excerpt="new") == {"evidence_changed"}
    assert changes(rule=None) == {"parser_regression"}
    assert "source_anomaly" in changes(source_state="error")
    assert "conflict" in changes(value="Other", url="https://careers.cern/jobs/tsc-co/")
    assert "incomplete" in changes(digest=None)
    for meaning in ("unknown", "unstated", "unrestricted"):
        term = Rule(dimension="nationality", meaning=meaning, evidence="explicit")
        assert "removed" in changes(rule=term)
    with pytest.raises(ValueError):
        Rule(dimension="residence", meaning="unrestricted")
    more = Rule(dimension="age", meaning="restricted", value="18+", evidence="18 or older")
    combined = Rule(op="all", children=(RULE, more))
    assert changes(rule=combined) == {"added", "logic_changed"}
    assert combined.semantic() == Rule(op="all", children=(more, RULE)).semantic()
    for op in ["any", "except"]:
        assert combined.semantic() != Rule(op=op, children=(RULE, more)).semantic()
    assert diff(OLD.model_copy(update={"rule": None}), OLD, T) == {"structured"}
    for field, code in [("status", "status_changed"), ("registration_deadline", "date_changed")]:
        a = OLD.model_copy(update={"field": field, "rule": None})
        assert code in diff(a, a.model_copy(update={"value": "other"}), T)


def test_knowledge_time_and_effective_time(tmp_path):
    now = [T]
    path = tmp_path / "facts.sqlite3"
    ledger = Ledger(path, clock=lambda: now[0])
    a = ledger.observe(OLD)
    assert ledger.observe(OLD) == a
    review = dict(reviewer="independent", basis="notice, paragraph 2")

    def read(valid=T, known=T):
        return ledger.resolve("a", "eligibility", valid=valid, known=known)

    assert read()[0] is None
    ledger.decide(a, "confirm", **review)
    now[0] = T + 2 * DAY
    b = ledger.observe(OLD.model_copy(update={"value": "new", "valid_from": T + DAY}))
    for decision in ["isolate", "reject"]:
        ledger.decide(b, decision, **review)
        assert read(T + DAY, now[0])[0] == OLD
    ledger.decide(b, "confirm", **review)
    assert read(T + DAY, T + DAY)[0] == OLD
    assert read(T, now[0])[0] == OLD
    assert read(T + DAY, now[0])[0].value == "new"
    now[0] += DAY
    ledger.decide(a, "rollback", **review)
    ledger.db.close()
    ledger = Ledger(path)
    assert read(T + DAY, now[0])[0] == OLD
    assert "expired" in read(T + DAY, T + 6 * DAY)[1]
    ledger.db.close()


def test_v1_migration_preserves_pending_and_rolls_back(tmp_path):
    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    db = Ledger(tmp_path / "observations.sqlite3")
    with pytest.raises(ValueError):
        db.migrate(dict(payload, items=[payload["items"][0], {}]))
    assert not db.db.execute("SELECT * FROM observations").fetchall()
    db.migrate(payload)
    db.migrate(payload)
    count = db.db.execute("SELECT count(DISTINCT item) FROM observations").fetchone()[0]
    assert count == len(payload["items"])
    assert not db.db.execute("SELECT * FROM decisions").fetchall()
    with pytest.raises(ValueError, match="unresolved"):
        db.decide(1, "confirm", reviewer="a", basis="test")
    db.db.close()


def test_independent_import_does_not_promote_observations_or_undo_rejections(tmp_path):
    from tools.veritas import references, review

    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    facts, reviewer, basis = references()
    instant = max(f.verified for f in facts) + timedelta(minutes=1)
    ledger = Ledger(tmp_path / "facts.db", clock=lambda: instant)
    try:
        assert all("unknown" in r["issues"] for r in review(ledger, payload, instant))
        ledger.import_review(facts, reviewer=reviewer, basis=basis)
        assert not any(r["issues"] for r in review(ledger, payload, instant))
        item = next(o for o in payload["items"] if o["id"] == facts[0].item)
        item["eligibility"]["note"] = "Everyone"
        assert "eligibility_changed" in review(ledger, payload, instant)[0]["issues"]
        ledger.decide(ledger.observe(facts[0]), "reject", reviewer="audit", basis="correction")
        ledger.import_review(facts, reviewer=reviewer, basis=basis)
        assert "unknown" in review(ledger, payload, instant)[0]["issues"]
        assert "expired" in review(ledger, payload, instant + 5 * DAY)[1]["issues"]
    finally:
        ledger.db.close()


def test_independent_deadline_and_eligibility_are_separate(tmp_path):
    from tools.veritas import references, review

    payload = json.loads(Path("docs/data/opportunities.json").read_bytes())
    facts, reviewer, basis = references()
    instant = max(f.verified for f in facts) + timedelta(minutes=1)
    ledger = Ledger(tmp_path / "facts.db", clock=lambda: instant)
    try:
        ledger.import_review(facts, reviewer=reviewer, basis=basis)
        item = next(o for o in payload["items"] if o["id"] == facts[0].item)
        item["registration_deadline"] = "2027-04-03T23:59:00+02:00"
        evidence = item["verification"]["field_evidence"]["registration_deadline"]
        evidence["excerpt"] = "Before 03/04/2027 at 23:59 (Geneva Time)"
        changed = [r for r in review(ledger, payload, instant) if r["issues"]]
        assert len(changed) == 1
        assert changed[0]["field"] == "registration_deadline"
        assert changed[0]["issues"] == ["date_changed", "evidence_changed"]
    finally:
        ledger.db.close()


def test_private_listing_bytes_must_match_before_parsing(tmp_path):
    import hashlib

    from tools.replay import listings

    sample = json.loads(Path("tests/private_listings.json").read_bytes())[0]
    folder = tmp_path / sample["source"]
    folder.mkdir()
    filename = hashlib.sha256(sample["url"].encode()).hexdigest()[:20] + ".html"
    (folder / filename).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Unreviewed sample"):
        listings(tmp_path)


def test_cycle_history_shares_a_url_but_never_an_item(tmp_path):
    import hashlib
    import sqlite3

    from crawler.facts import Observation, OpportunityCycle, OpportunitySeries

    ledger = Ledger(tmp_path / "cycles.db", clock=lambda: T)
    series = OpportunitySeries(id="technical", source_id="cern")
    first = OpportunityCycle(series=series, item="cern-2026", period="2026")
    second = OpportunityCycle(series=series, item="cern-2027", period="2027")

    def capture(cycle, raw=b"test"):
        observation = Observation(
            cycle=cycle, url=OLD.url, fetched=T, sha256=hashlib.sha256(raw).hexdigest()
        )
        return ledger.capture(observation, raw)

    try:
        a = capture(first)
        assert capture(first) == a != capture(second)
        with pytest.raises(ValueError, match="identity"):
            capture(second.model_copy(update={"item": first.item}))
        with pytest.raises(ValueError, match="identity"):
            capture(first.model_copy(update={"item": "cern-duplicate"}))
        with pytest.raises(ValueError, match="Capture conflict"):
            capture(first, b"changed")
        fact = OLD.model_copy(update={"item": first.item})
        with pytest.raises(ValueError, match="mismatch"):
            ledger.interpret(capture(second), fact)
        oid = ledger.interpret(a, fact)
        assert oid == ledger.interpret(a, fact)
        assert ledger.interpret(a, fact.model_copy(update={"adapter": "v2"})) != oid
        assert not ledger.resolve(first.item, fact.field, valid=T, known=T)[0]
        ledger.decide(oid, "confirm", reviewer="test", basis="test evidence")
        assert ledger.resolve(first.item, fact.field, valid=T, known=T)[0] == fact
        assert not ledger.resolve(second.item, fact.field, valid=T, known=T)[0]
        for sql in (
            "UPDATE captures SET digest='x'",
            "DELETE FROM observations",
            "UPDATE decisions SET action='reject'",
            "DELETE FROM interpretations",
            "INSERT OR REPLACE INTO series VALUES('technical','another')",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="append only"):
                ledger.db.execute(sql)
        assert ledger.db.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        ledger.db.close()
