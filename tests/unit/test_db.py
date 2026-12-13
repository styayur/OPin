"""SQLite layer: migrations, change tracking, quarantine and run bookkeeping."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from crawler.models.opportunity import Opportunity
from crawler.storage.db import Database, canonical_json, effective_deadline, now_iso
from tests.conftest import make_opportunity


@pytest.fixture
def db(tmp_path):
    handle = Database(tmp_path / "index.sqlite3")
    handle.init_schema()
    yield handle
    handle.close()


def record(**overrides) -> Opportunity:
    payload = make_opportunity(**overrides)
    return Opportunity.model_validate(payload)


def test_schema_is_created_and_versioned(db) -> None:
    assert db.get_meta("schema_version") == "1"
    assert db.count() == 0


def test_first_write_is_new_and_readable(db) -> None:
    opp = record()
    assert db.upsert_opportunity(opp, publishable=True, source_id="mlh") == "new"
    stored = db.get_opportunity(opp.id)
    assert stored is not None
    assert stored.title == opp.title
    assert canonical_json(stored) == canonical_json(opp)


def test_identical_rewrite_is_unchanged(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    discovered = len(db.recent_changes())
    assert db.upsert_opportunity(opp, publishable=True, source_id="mlh") == "unchanged"
    assert len(db.recent_changes()) == discovered
    kinds = {row["kind"] for row in db.recent_changes()}
    assert kinds == {"discovered"}


def test_real_edits_are_diffed_and_logged(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    moved = record(
        registration_deadline=date(2026, 4, 1),
        date_precision={"registration_deadline": "date"},
        title="MLH 2026 Spring Hackathon (updated)",
    )
    assert db.upsert_opportunity(moved, publishable=True, source_id="mlh") == "updated"
    rows = list(db._conn.execute("SELECT kind, field FROM change_log WHERE field IS NOT NULL"))
    assert {r["field"] for r in rows} == {"title", "registration_deadline"}
    assert {r["kind"] for r in rows} == {"content_updated", "registration_deadline_set"}


def test_a_deadline_moved_earlier_is_logged_as_shortened(db) -> None:
    late = record(
        registration_deadline=date(2026, 4, 1), date_precision={"registration_deadline": "date"}
    )
    db.upsert_opportunity(late, publishable=True, source_id="mlh")
    early = record(
        registration_deadline=date(2026, 3, 1), date_precision={"registration_deadline": "date"}
    )
    db.upsert_opportunity(early, publishable=True, source_id="mlh")
    kinds = [row["kind"] for row in db.recent_changes() if row["field"] == "registration_deadline"]
    assert kinds == ["registration_deadline_shortened"]


def test_unpublishable_records_are_kept_but_flagged(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=False, source_id="mlh")
    assert db.count() == 1
    assert db.count(publishable_only=True) == 0


def test_quarantine_hides_a_record_and_release_restores_it(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    db.quarantine(
        opp.id, reason="conflicting_deadline", detail="two deadlines disagree", source_id="mlh"
    )
    assert db.count(publishable_only=True) == 0
    assert len(db.quarantined()) == 1
    db.release_quarantine(opp.id)
    assert db.count(publishable_only=True) == 1


def test_quarantine_twice_updates_the_same_row(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    db.quarantine(opp.id, reason="a", detail="first", source_id="mlh")
    db.quarantine(opp.id, reason="b", detail="second", source_id="mlh")
    rows = db.quarantined()
    assert len(rows) == 1
    assert rows[0]["reason"] == "b"


def test_documents_record_etag_state_for_conditional_gets(db) -> None:
    db.record_document(
        url="https://www.mlh.com/seasons/2026/events.md",
        source_id="mlh",
        status=200,
        etag='W/"abc"',
        last_modified="Mon, 01 Dec 2026 00:00:00 GMT",
        content_hash="a" * 64,
        fetched_at=now_iso(),
    )
    state = db.document_state("https://www.mlh.com/seasons/2026/events.md")
    assert state["etag"] == 'W/"abc"'
    assert db.unchanged_document("https://www.mlh.com/seasons/2026/events.md", "a" * 64) is True
    assert db.unchanged_document("https://www.mlh.com/seasons/2026/events.md", "b" * 64) is False


def test_unknown_document_is_never_claimed_unchanged(db) -> None:
    assert db.unchanged_document("https://www.mlh.com/nope", "c" * 64) is False


def test_run_history_records_outcomes(db) -> None:
    run_id = db.start_run("collect", ["mlh", "cie"])
    db.finish_run(run_id, discovered=4, inserted=2, updated=1, rejected=0)
    last = db.last_run()
    assert last["mode"] == "collect"
    assert last["inserted"] == 2
    assert last["finished_at"] is not None
    assert len(db.run_history()) == 1


def test_sources_are_upserted_by_id(db) -> None:
    db.upsert_source({"id": "mlh", "name": "MLH", "health": "fresh", "enabled": 1})
    db.upsert_source({"id": "mlh", "name": "MLH", "health": "stale", "enabled": 1})
    rows = db.source_rows()
    assert len(rows) == 1
    assert rows[0]["health"] == "stale"


def test_evidence_is_stored_with_the_record(db) -> None:
    opp = record(
        verification={
            "source_grade": "A",
            "field_evidence": {
                "registration_deadline": {
                    "source_url": "https://www.mlh.com/seasons/2026/events",
                    "observed_at": datetime(2026, 12, 13, tzinfo=UTC),
                    "excerpt": "Apply by March 1",
                    "method": "regex",
                }
            },
        }
    )
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    db.store_evidence(opp)
    rows = list(db._conn.execute("SELECT field, excerpt FROM evidence"))
    assert [r["field"] for r in rows] == ["registration_deadline"]
    assert rows[0]["excerpt"] == "Apply by March 1"


def test_run_stats_ignore_unknown_keys(db) -> None:
    run_id = db.start_run("collect", ["mlh"])
    db.finish_run(run_id, inserted=3, total_made_up_number=99)
    assert db.last_run()["inserted"] == 3


def test_quarantine_release_restores_the_previous_visibility(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=False, source_id="mlh")
    db.quarantine(opp.id, reason="gate_failed", detail="missing evidence", source_id="mlh")
    db.release_quarantine(opp.id)
    assert db.count(publishable_only=True) == 0


def test_effective_deadline_prefers_submission_then_registration(db) -> None:
    both = record(
        submission_deadline=date(2026, 5, 1),
        registration_deadline=date(2026, 4, 1),
        date_precision={"submission_deadline": "date", "registration_deadline": "date"},
    )
    value, kind = effective_deadline(both)
    assert (value, kind) == (date(2026, 5, 1), "submission")
    only_reg = record(
        registration_deadline=date(2026, 4, 1), date_precision={"registration_deadline": "date"}
    )
    assert effective_deadline(only_reg) == (date(2026, 4, 1), "registration")
    assert effective_deadline(record()) == (None, None)


def test_transaction_rolls_back_on_failure(db) -> None:
    opp = record()
    db.upsert_opportunity(opp, publishable=True, source_id="mlh")
    with pytest.raises(RuntimeError):
        with db.transaction():
            db._conn.execute("DELETE FROM opportunities WHERE id = ?", (opp.id,))
            raise RuntimeError("boom")
    assert db.get_opportunity(opp.id) is not None


def test_reopening_a_database_keeps_the_data(tmp_path) -> None:
    path = tmp_path / "index.sqlite3"
    first = Database(path)
    first.init_schema()
    opp = record()
    first.upsert_opportunity(opp, publishable=True, source_id="mlh")
    first.close()

    second = Database(path)
    second.init_schema()
    assert second.get_opportunity(opp.id) is not None
    second.close()


def test_iter_opportunities_yields_validated_models(db) -> None:
    for slug in ("alpha-event-2026", "bravo-event-2026"):
        db.upsert_opportunity(record(id=slug), publishable=True, source_id="mlh")
    ids = sorted(o.id for o in db.iter_opportunities(publishable_only=True))
    assert ids == ["alpha-event-2026", "bravo-event-2026"]
