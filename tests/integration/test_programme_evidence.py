"""Programme listing, timing and provenance regressions. These use synthetic pages."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from crawler import pipeline
from crawler.adapters.programmes import ProgrammeAdapter
from crawler.publish import build_ics, build_rss, public_dict
from crawler.sources import load_registry
from crawler.storage.db import Database
from tests.security.test_client import make_client
from tests.unit.test_pipeline import spec as demo_source
from tests.unit.test_publish import SITE, _article
from tools.check_site import check_subscriptions


def entries(key, page):
    origin = {
        "esa": "https://education.esa.int/training_current_opportunities/",
        "doe": "https://science.osti.gov/wdts/suli/Key-Dates",
        "gsoc": "https://developers.google.com/open-source/gsoc/timeline",
        "cern": "https://careers.cern/jobs/tsc-me/",
    }
    return ProgrammeAdapter().entries(SimpleNamespace(id=key), page, origin[key])


def esa(course, status):
    return (
        f"<tr><td>Spring</td><td>{course}</td><td>10 January 2028, 12:00 CET</td>"
        f"<td>Training</td><td>{status}</td></tr>"
    )


def table(*rows):
    return "<table><tr><th>Courses</th></tr>" + "".join(rows) + "</table>"


def test_esa_cannot_borrow_another_rows_link():
    wrong = '<a href="/apply-for-old/">Open</a>'
    first = esa("New programme", "Open")
    second = esa("Old programme " + wrong, "Closed")
    with pytest.raises(ValueError):
        entries("esa", table(first, second))


@pytest.mark.parametrize("suffix", ["?tracking=origin", "#unrelated", ""])
def test_esa_status_link_belongs_to_the_reviewed_path(suffix):
    markup = esa("Training", f'<a href="/apply-for-course/{suffix}">Open</a>')
    if suffix:
        with pytest.raises(ValueError):
            entries("esa", table(markup))
    else:
        (row,) = entries("esa", table(markup))
        assert row.url == "https://education.esa.int/apply-for-course/"
        assert row.fields["registration_deadline"] == "2028-01-10T12:00:00+01:00"


@pytest.mark.parametrize(
    "last",
    [
        "",
        "<td>November 1, 2026 5:00 PM ET</td>",
        "<td>January 1, 2025 5:00 PM ET</td><td>January 1, 2028 5:00 PM ET</td>",
    ],
)
def test_doe_never_mixes_deadlines_across_terms(last):
    calendar = f"""
        <table><tr><td>SULI Internship Term:</td><td>Spring 2027</td><td>Summer 2027</td></tr>
        <tr><td>On-line Application Opens</td><td>May 1, 2026</td><td>December 1, 2026</td></tr>
        <tr><td>Applications including recommendations Due</td>
        <td>January 6, 2027 5:00 PM ET</td>{last}</tr></table>"""
    with pytest.raises(ValueError):
        entries("doe", calendar)


def test_reversed_gsoc_window_requires_review():
    page = (
        "2028 Timeline March 30 - 18:00 UTC GSoC contributor application period begins "
        "March 15 - 18:00 UTC GSoC contributor application deadline"
    )
    with pytest.raises(ValueError):
        entries("gsoc", page)


@pytest.mark.parametrize("remark", ["Applications are now closed", "Applications have closed"])
def test_closure_overrides_a_residual_cern_deadline(remark):
    with pytest.raises(ValueError):
        entries("cern", f"<h1>Internship</h1>{remark}. Before 03/03/2027 at 23:59 (Geneva Time)")


def test_unconditional_request_cannot_validate_an_old_page(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "cache")
    db = Database(tmp_path / "db.sqlite3")
    url = "https://www.mlh.com/old"
    client = make_client([(200, {"Content-Type": "text/html"}, b"old"), (304, {}, b"")])
    try:
        assert pipeline.read_document(client, db, url, "mlh") == ("old", "fresh")
        prior = db.document_state(url)
        assert pipeline.read_document(client, db, url, "mlh") == (None, "unexpected_304")
        assert prior == db.document_state(url)
    finally:
        db.close()


@pytest.mark.parametrize("redirect", [False, True])
def test_a_validator_is_not_sent_after_a_redirect(tmp_path, monkeypatch, redirect):
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "cache")
    db = Database(tmp_path / "db.sqlite3")
    url = "https://www.mlh.com/old"
    replies = [(200, {"Content-Type": "text/html", "etag": '"first"'}, b"old")]
    if redirect:
        replies.append((301, {"location": "/old/"}, b""))
    replies.append((304, {}, b""))
    client = make_client(replies)
    try:
        assert pipeline.read_document(client, db, url, "mlh") == ("old", "fresh")
        prior = db.document_state(url)
        outcome = pipeline.read_document(client, db, url, "mlh")
        assert client._client.calls[1][1]["If-None-Match"] == '"first"'
        if redirect:
            assert "If-None-Match" not in client._client.calls[-1][1]
            assert outcome == (None, "unexpected_304")
            assert db.document_state(url) == prior
        else:
            assert outcome == ("old", "unchanged")
    finally:
        db.close()


@pytest.mark.parametrize("target", ["/wdts/cci/Key-Dates", "/wdts/suli/Key-Dates/"])
def test_a_redirect_must_not_move_a_deadline_between_programmes(tmp_path, monkeypatch, target):
    from tests.integration.test_release import PROGRAMMES

    spec = next(s for s in load_registry().enabled_sources() if s.id == "doe")
    spec = spec.model_copy(update={"entry_urls": spec.entry_urls[:1]})
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "cache")
    html = "<main><h1>Applications</h1>" + PROGRAMMES["doe"] + "</main>"
    client = make_client(
        [(301, {"location": target}, b""), (200, {"content-type": "text/html"}, html.encode())],
        hosts=set(spec.allowed_hosts),
    )
    db = Database(tmp_path / "db.sqlite3")
    try:
        result = pipeline.run([spec], db, client=client)
        if "/cci/" in target:
            assert result.failed and result.outcomes[0].error == "fetch_error:identity_mismatch:200"
            assert not db.count()
        else:
            assert not result.failed and db.count() == 1
    finally:
        db.close()


def test_unexpected_304_does_not_fall_back_to_an_unverified_card(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "cache")
    db = Database(tmp_path / "db.sqlite3")
    listing = (
        '<ul class="news"><li><a href="/list/1"><span class="t">阅读创作征集</span></a></li></ul>'
    )
    client = make_client(
        [(200, {"Content-Type": "text/html; charset=utf-8"}, listing.encode()), (304, {}, b"")],
        hosts={"demo.example.org"},
    )
    try:
        (result,) = pipeline.run([demo_source()], db, client=client).outcomes
        assert result.error == "unexpected_304"
        assert result.rejected == 1 and db.count() == 0
    finally:
        db.close()


def test_an_offline_opening_cannot_turn_into_a_verified_opportunity(tmp_path, monkeypatch):
    now = datetime(2026, 12, 18, tzinfo=UTC)
    spec = next(s for s in load_registry().enabled_sources() if s.id == "gsoc")
    page = (
        "2028 Timeline March 15 - 18:00 UTC GSoC contributor application period begins "
        "March 30 - 18:00 UTC GSoC contributor application deadline"
    )
    monkeypatch.setattr(pipeline, "_now", lambda: now)
    monkeypatch.setattr(pipeline, "fixture_text", lambda base, url: page)
    db = Database(tmp_path / "db.sqlite3")
    try:
        report = pipeline.run([spec], db, mode="offline")
        assert not report.failed
        (item,) = db.iter_opportunities()
        assert item.registration_opens_at
        assert item.verification.reviewed_at is None
        assert item.status == "unknown"
    finally:
        db.close()


def test_root_and_category_subscriptions_cannot_silently_lose_updates(tmp_path, monkeypatch):
    from tools import check_site

    monkeypatch.setattr(check_site, "SITE", tmp_path)
    item = _article('<div class="article">报名截止：2027年2月1日</div>')
    stamp = "2026-12-13T09:00:00Z"
    payload = {"items": [public_dict(item)], "generated_at": stamp}
    feed = build_rss([item], site_url=SITE, generated_at=stamp)
    root = tmp_path / "feed.xml"
    root.write_text(feed, encoding="utf-8")
    for category in item.categories:
        folder = tmp_path / "category" / category
        folder.mkdir(parents=True)
        (folder / "feed.xml").write_text(feed, encoding="utf-8")
        (folder / "calendar.ics").write_bytes(build_ics([item], generated_at=stamp).encode())
    problems = []
    check_subscriptions(problems, payload)
    assert not problems
    folder = tmp_path / "category" / item.categories[0]
    root.write_text(build_rss([], site_url=SITE, generated_at=stamp), encoding="utf-8")
    (folder / "feed.xml").write_text(feed.replace(item.id, "wrong-id"), encoding="utf-8")
    (folder / "calendar.ics").write_bytes(build_ics([], generated_at=stamp).encode())
    check_subscriptions(problems, payload)
    assert len(problems) == 3
