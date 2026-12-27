"""Regression cases for evidence timing and per-source rollback."""

from datetime import UTC, datetime, timedelta

import pytest

from crawler.pipeline import RunReport, SourceOutcome
from crawler.sources import load_registry
from tools.refresh import successful_partition


def test_programme_parsing_crosses_second_boundary(monkeypatch, tmp_path):
    from crawler import pipeline
    from crawler.storage.db import Database
    from tests.integration.test_release import PROGRAMMES
    from tests.security.test_client import make_client
    from tools.refresh import observed_in_run

    spec = next(x for x in load_registry().enabled_sources() if x.id == "gsoc")
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    begin = datetime(2026, 12, 27, 10, tzinfo=UTC)
    ticks = iter(begin + timedelta(seconds=i) for i in range(100))
    monkeypatch.setattr(pipeline, "_now", lambda: next(ticks))
    db = Database(tmp_path / "opportunities.db")
    client = make_client(
        [(200, {"content-type": "text/html"}, PROGRAMMES["gsoc"].encode())],
        hosts=set(spec.allowed_hosts),
        paths=tuple(),
    )
    try:
        report = pipeline.run([spec], db, client=client)
        (row,) = db.iter_opportunities(publishable_only=True)
        assert observed_in_run(row, None, report, spec)
        assert row.source.last_seen_at == datetime.fromisoformat(
            db.document_state(spec.entry_urls[0])["fetched_at"]
        )
    finally:
        client.close()
        db.close()


def test_isolation_cannot_hide_failed_writes():
    policies = {
        s.id: s for s in load_registry().enabled_sources() if s.id in {"cie", "chinawriter"}
    }
    broken = SourceOutcome("cie", requests=2, rolled_back=True, error="404")
    ok = SourceOutcome("chinawriter", requests=3, discovered=1, unchanged=1, egress_mode="direct")
    report = RunReport(1, "live", datetime.now(UTC).isoformat(), outcomes=[broken, ok])
    part, failed = successful_partition(report, policies, {}, {})
    assert failed == {"cie"} and part.outcomes == [ok] and report.outcomes == [broken, ok]
    broken.inserted = 1
    with pytest.raises(ValueError, match="Rollback"):
        successful_partition(report, policies, {}, {})
