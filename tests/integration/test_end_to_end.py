"""End to end, offline: two fake sites on disk in, a portal and feeds out.

Nothing here reaches a socket. The fixtures are written by the test, in the shape
the adapters expect, so the assertions cover the wiring between stages — the part
unit tests cannot see and a live crawl cannot reproduce on demand.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from crawler import pipeline
from crawler.models.source import SourceSpec
from crawler.pipeline import run
from crawler.site import build
from crawler.storage.db import Database
from tests.unit import test_pipeline as tp

TODAY = date(2026, 12, 13)

LISTING = """
<ul class="news">
  <li><a href="/list/1.html"><span class="date">2026-12-02</span>
       <span class="t">城市诗歌奖征稿</span></a></li>
  <li><a href="/list/2.html"><span class="date">2026-11-11</span>
       <span class="t">年度摄影展公告</span></a></li>
</ul>
"""

DATED = """
<html><body>
<div class="article">
  <h2>城市诗歌奖征稿</h2>
  <p>主办单位：市诗歌学会</p>
  <p>报名截止：2026年12月18日</p>
  <p>作品截稿日期：2027年1月10日17:00</p>
  <p>参赛费用：免费</p>
  <p>总奖金池：50000 元</p>
</div>
</body></html>
"""

UNDATED = """
<html><body>
<div class="article"><h2>年度摄影展公告</h2><p>展品征集进行中，详情见馆内公告。</p></div>
</body></html>
"""


def _spec(source_id: str, host: str) -> SourceSpec:
    payload = dict(tp.spec().model_dump())
    payload.update(
        {
            "id": source_id,
            "homepage": f"https://{host}/",
            "allowed_hosts": [host],
            "entry_urls": [f"https://{host}/list/index.html"],
            "policy_review": {
                "status": "approved",
                "reviewed_at": "2026-12-01",
                "reviewer": "styayur",
                "robots_url": f"https://{host}/robots.txt",
                "robots_allows": True,
            },
        }
    )
    return SourceSpec.model_validate(payload)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fixtures folder the pipeline believes is its own, plus a fresh database."""
    fixtures = tmp_path / "fixtures"
    for source_id, host in (("poetry", "poetry.example.org"), ("photo", "photo.example.org")):
        base = fixtures / source_id
        base.mkdir(parents=True)
        listing_url = f"https://{host}/list/index.html"
        (base / f"{pipeline._slug(listing_url)}.html").write_text(LISTING, encoding="utf-8")
        (base / f"{pipeline._slug(f'https://{host}/list/1.html')}.html").write_text(
            DATED, encoding="utf-8"
        )
        (base / f"{pipeline._slug(f'https://{host}/list/2.html')}.html").write_text(
            UNDATED, encoding="utf-8"
        )
    monkeypatch.setattr(pipeline, "FIXTURES_DIR", fixtures)
    db = Database(tmp_path / "index.sqlite3")
    db.init_schema()
    yield db, tmp_path
    db.close()


def test_two_sources_produce_records_a_gate_and_a_portal(world):
    db, tmp = world
    report = run(
        [_spec("poetry", "poetry.example.org"), _spec("photo", "photo.example.org")],
        db,
        mode="offline",
        today=TODAY,
    )
    totals = report.totals
    assert report.failed is False
    assert totals["discovered"] == 4, totals
    assert totals["requests"] == 0, "offline must not count a single request"

    records = list(db.iter_opportunities(publishable_only=True))
    titles = {o.title for o in records}
    assert "城市诗歌奖征稿" in titles
    dated = next(o for o in records if o.title == "城市诗歌奖征稿")
    assert dated.registration_deadline == date(2026, 12, 18)
    assert dated.submission_deadline == date(2027, 1, 10)
    assert dated.entry_fee.status == "free"
    assert dated.prize.amount_basis == "total_pool", "a pool is never a single award"
    evidence = dated.verification.field_evidence
    assert all(ev.source_url.startswith("https://") for ev in evidence.values())
    # The same notice on the second host joins it as an alternate instead of becoming
    # a second entry a reader would have to compare by hand.
    assert len(dated.alternates) == 1
    assert dated.alternates[0].canonical_url.startswith("https://photo.example.org/")
    assert totals["merged"] == 2, "the undated twin merged too, then stayed unpublished"

    summary = build(db, tmp / "site", today=TODAY, site_url="https://example.test/OPin")
    assert summary["records"] == len(records)
    payload = json.loads((tmp / "site" / "data" / "opportunities.json").read_text(encoding="utf-8"))
    assert len(payload["items"]) == summary["records"]
    assert (tmp / "site" / "feed.xml").exists()


def test_a_broken_source_does_not_stop_the_other(world, tmp_path, monkeypatch):
    db, _ = world
    broken = _spec("missing", "missing.example.org")
    report = run(
        [broken, _spec("poetry", "poetry.example.org")],
        db,
        mode="offline",
        today=TODAY,
    )
    by_id = {o.source_id: o for o in report.outcomes}
    assert by_id["missing"].discovered == 0 and by_id["missing"].error
    assert by_id["poetry"].discovered == 2, "the healthy source still completes"


def test_rerunning_the_same_documents_changes_nothing(world):
    db, _ = world
    specs = [_spec("poetry", "poetry.example.org"), _spec("photo", "photo.example.org")]
    first = run(specs, db, mode="offline", today=TODAY).totals
    second = run(specs, db, mode="offline", today=TODAY).totals
    assert first["inserted"] == 2
    assert second["inserted"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] + second["merged"] == first["discovered"], (first, second)


def test_live_empty_failure_and_offline_replay_preserve_verified_record(world, monkeypatch):
    from tests.security.test_client import make_client

    db, tmp = world
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp / "private")
    host = "poetry.example.org"
    specs = [_spec("poetry", host)]
    page = (200, {"content-type": "text/html"}, LISTING.encode())
    for detail in [DATED, "<div class='article'></div>"]:
        client = make_client(
            [page, (200, {"content-type": "text/html"}, detail.encode())], hosts={host}
        )
        run(specs, db, client=client, limit=1, today=TODAY)
        current = next(db.iter_opportunities(publishable_only=True))
        assert current.registration_deadline == date(2026, 12, 18)
        if detail == DATED:
            first = current
            assert first.verification.reviewed_at
        else:
            assert current == first
    stamp = db.get_meta("last_live_at")
    client = make_client([(503, {}, b"")] * 2, hosts={host})
    failed = run(specs, db, client=client, today=TODAY)
    assert failed.failed and failed.totals["requests"] == 2
    assert db.get_opportunity(first.id) == first
    report = run(specs, db, mode="offline", limit=1, today=TODAY)
    assert report.totals["requests"] == 0
    assert db.get_meta("last_live_at") == stamp
    assert db.get_opportunity(first.id) == first
