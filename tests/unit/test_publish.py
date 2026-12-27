"""Publication: the feeds, the dataset and the static portal.

The rules tested here are the invisible ones: text that came off a page is never
re-inserted as markup, a notice with no stated date never enters the calendar, and
every link keeps working from whatever path GitHub Pages serves the site at.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

from crawler.adapters import get_adapter
from crawler.adapters.base import Entry
from crawler.models.opportunity import Opportunity
from crawler.publish import (
    build_dataset,
    build_ics,
    build_rss,
    order_for_feed,
    public_dict,
    write_atomic,
    xml_text,
)
from crawler.record import build_record
from crawler.site import build, detail_page
from crawler.storage.db import Database
from tests.unit import test_pipeline as tp

TODAY = tp.TODAY
GENERATED = datetime(2026, 12, 13, 9, 0, tzinfo=UTC).isoformat(timespec="seconds") + "Z"
SITE = "https://styayur.github.io/OPin"
OPIND = "https://opendata.org/schemas/opindex/1"


def _article(body: str, title: str = "春季创作大赛启事") -> Opportunity:
    source = tp.spec()
    entry = Entry(url="https://demo.example.org/list/9.html", title=title)
    parsed = get_adapter("html_list").detail(source, body, entry.url)
    return build_record(source, entry, parsed, fetched_at=tp.NOW, today=TODAY)


def _undated() -> Opportunity:
    return _article("<div class='article'><p>本馆长期征集馆史资料</p></div>", "馆史资料征集")


def test_page_markup_never_becomes_page_markup_again():
    opp = _article(
        "<div class='article'><p><img src=x onerror=alert(1)></p></div>", "标题 <b>粗</b>"
    )
    page = detail_page(opp, depth=0).html
    assert "<img src=x" not in page
    assert "&lt;b&gt;" in page
    feed = build_rss([tp._opp()], site_url=SITE, generated_at=GENERATED)
    assert "onerror=" not in feed


def test_xml_text_escapes_what_would_break_the_document():
    assert xml_text('a & b <c> "d"') == "a &amp; b &lt;c&gt; &quot;d&quot;"
    assert xml_text(None) == ""


def test_the_rss_item_points_at_https_and_keeps_the_source_id():
    feed = build_rss([tp._opp()], site_url=SITE, generated_at=GENERATED)
    root = ET.fromstring(feed)  # noqa: S314 - parsing our own feed, not a fetched document
    item = root.find("channel/item")
    assert item is not None
    assert item.findtext("guid").startswith("demo-")
    assert item.findtext(f"{{{OPIND}}}canonicalUrl") == "https://demo.example.org/list/9.html"
    assert item.findtext("link").startswith("https://")


def test_the_calendar_holds_only_stated_dates_and_survives_republishing():
    dated = tp._opp()
    text = build_ics([dated, _undated()], generated_at=GENERATED)
    assert text.count("BEGIN:VEVENT") == 2
    assert f"DTSTART;VALUE=DATE:{dated.registration_deadline:%Y%m%d}" in text
    assert _undated().id == dated.id  # same fixture URL
    assert "Registration closes" in text and "Submissions close" in text
    day = dated.submission_deadline.strftime("%Y%m%d")
    assert f"DTSTART;VALUE=DATE:{day}" in text
    assert "\r\n" in text
    again = build_ics([dated, _undated()], generated_at="2027-01-01T00:00:00Z")
    assert re.findall(r"^UID:(.*)$", text, re.M) == re.findall(r"^UID:(.*)$", again, re.M)


def test_a_month_only_deadline_stays_a_month():
    opp = _article("<div class='article'><p>作品截稿日期：2027年1月</p></div>")
    assert opp.date_precision["submission_deadline"] == "month"
    assert "2027-01" in detail_page(opp, depth=0).html


def test_the_dataset_round_trips_into_the_record_it_came_from():
    opp = tp._opp()
    payload = json.loads(build_dataset([opp], generated_at=GENERATED, counts={"publishable": 1}))
    assert payload["license"] == "NOASSERTION" and payload["attribution"]
    restored = Opportunity.model_validate(payload["items"][0])
    assert restored == opp
    assert public_dict(opp)["id"] == opp.id


def test_the_nearest_open_deadline_leads_the_feed():
    near = _article("<div class='article'><p>作品截稿日期：2026年12月20日</p></div>", "近期截止")
    far = _article("<div class='article'><p>作品截稿日期：2027年9月1日</p></div>", "远期截止")
    quiet = _undated()
    order = order_for_feed([far, quiet, near], today=TODAY)
    assert [o.title for o in order] == ["近期截止", "远期截止", "馆史资料征集"]


def test_an_atomic_write_replaces_the_file_and_leaves_no_trash(tmp_path):
    target = tmp_path / "out" / "index.json"
    write_atomic(target, '{"a": 1}')
    write_atomic(target, '{"a": 2}')
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2}
    assert [p.name for p in target.parent.iterdir()] == ["index.json"]


# ------------------------------------------------------------ portal ----


def _seed(tmp_path: Path) -> Database:
    db = Database(tmp_path / "portal.db")
    db.init_schema()
    for opp in (tp._opp(), _article("<div class='article'></div>", "占位记录")):
        db.upsert_opportunity(opp, publishable=True, source_id=opp.source.source_id)
    return db


def test_the_portal_builds_pages_feeds_and_a_status_file(tmp_path):
    db = _seed(tmp_path)
    try:
        summary = build(db, tmp_path / "site", today=TODAY, site_url=SITE)
    finally:
        db.close()
    out = tmp_path / "site"
    assert summary["records"] >= 1
    for name in ("index.html", "open.html", "method.html", "feed.xml", "calendar.ics"):
        assert (out / name).exists(), name
    assert (out / ".nojekyll").exists()
    assert (out / "assets" / "style.css").exists()
    status = json.loads((out / "data" / "status.json").read_text(encoding="utf-8"))
    assert status["counts"]["publishable"] == summary["records"]


def test_portal_links_stay_relative_so_any_base_path_works(tmp_path):
    db = _seed(tmp_path)
    try:
        build(db, tmp_path / "site", today=TODAY, site_url=SITE)
    finally:
        db.close()
    site = tmp_path / "site"
    detail = next((site / "opportunity").glob("*/index.html")).read_text(encoding="utf-8")
    for markup in ((site / "index.html").read_text(encoding="utf-8"), detail):
        for href in re.findall(r'href="([^"]+)"', markup):
            if href.startswith("https://"):
                # Only the repository and the notice itself may be absolute links.
                assert "github.io" not in href, href
                continue
            assert not href.startswith(("http://", "file:", "//", "/")), href
    assert 'http-equiv="Content-Security-Policy"' in detail


def test_every_generated_link_resolves_inside_the_built_site(tmp_path):
    """A "../" counted from the wrong folder is invisible in a diff and broken live."""
    db = _seed(tmp_path)
    try:
        build(db, tmp_path / "site", today=TODAY, site_url=SITE)
    finally:
        db.close()
    site = tmp_path / "site"
    checked = 0
    for page in site.rglob("*.html"):
        base = page.parent
        markup = page.read_text(encoding="utf-8")
        for ref in re.findall(r'(?:href|src)="([^"#]+)"', markup):
            if ref.startswith(("https://", "http://", "mailto:", "data:")):
                continue
            checked += 1
            target = (base / ref).resolve()
            assert target.exists() or (target / "index.html").exists(), f"{page.name}: {ref}"
    assert checked > 20
