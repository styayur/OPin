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
    assert not current and len(stale) == 4 and queue[key] == {"item_conflict"}
    db.db.close()
