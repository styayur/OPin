"""Collection: adapters, the record builder and the verification gate.

The markup here is written for the test, not copied from a site: a snapshot of a
real page would go stale and would not say which behaviour it pins down.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from crawler.adapters import get_adapter
from crawler.adapters.base import Entry
from crawler.models.source import SourceSpec
from crawler.pipeline import verify
from crawler.record import build_record, derive_status, stable_id
from crawler.verification.dedup import is_duplicate, merge_alternate

TODAY = date(2026, 12, 13)
NOW = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)


def spec(**overrides) -> SourceSpec:
    payload = {
        "id": "demo",
        "name": "Demo Listings",
        "homepage": "https://demo.example.org/",
        "enabled": True,
        "source_type": "university_announcement",
        "expected_grade": "B",
        "allowed_hosts": ["demo.example.org"],
        "entry_urls": ["https://demo.example.org/list/index.html"],
        "detail_path_prefixes": ["/list/"],
        "adapter": "html_list",
        "adapter_config": {
            "row_selector": "ul.news li",
            "link_selector": "a",
            "date_selector": "span.date",
            "title_selector": "span.t",
            "body_selector": "div.article",
        },
        "policy_review": {
            "status": "approved",
            "reviewed_at": "2026-12-01",
            "reviewer": "styayur",
            "robots_url": "https://demo.example.org/robots.txt",
            "robots_allows": True,
        },
    }
    payload.update(overrides)
    return SourceSpec.model_validate(payload)


LISTING = """
<ul class="news">
  <li><a href="/list/9.html"><span class="date">2026-12-01</span>
       <span class="t">春季创作大赛启事</span></a></li>
  <li><a href="/list/8.html"><span class="date">2026-11-20</span>
       <span class="t">馆际互借说明</span></a></li>
  <li><a href="https://elsewhere.example.com/x.html"><span class="t">off site</span></a></li>
</ul>
"""

ARTICLE = """
<html><head><meta name="PubDate" content="2026-12-01"></head><body>
<div class="article">
  <h2>春季创作大赛启事</h2>
  <p>主办单位：某某美术家协会</p>
  <p>报名截止：2026年12月20日</p>
  <p>作品截稿日期：2027年1月31日17:00</p>
  <p>参赛费用：免费</p>
  <p>奖项设置：一等奖奖金 20000 元（总额）</p>
</div>
</body></html>
"""


def test_listing_rows_keep_their_own_url_date_and_title():
    rows = get_adapter("html_list").entries(
        spec(), LISTING, "https://demo.example.org/list/index.html"
    )
    assert [r.title for r in rows] == ["春季创作大赛启事", "馆际互借说明"]
    assert rows[0].url == "https://demo.example.org/list/9.html"
    assert rows[0].published == "2026-12-01"


def test_a_row_pointing_off_the_registry_never_becomes_an_entry():
    rows = get_adapter("html_list").entries(
        spec(), LISTING, "https://demo.example.org/list/index.html"
    )
    assert all("elsewhere.example.com" not in r.url for r in rows)


def test_line_structure_survives_flattening():
    parsed = get_adapter("html_list").detail(
        spec(), ARTICLE, "https://demo.example.org/list/9.html"
    )
    assert "主办单位：某某美术家协会" in parsed.body
    assert "某某美术家协会 报名截止" not in parsed.body


def test_registration_and_submission_are_not_the_same_slot():
    source = spec()
    entry = Entry(
        url="https://demo.example.org/list/9.html",
        title="春季创作大赛启事",
        listing_url="",
    )
    parsed = get_adapter("html_list").detail(source, ARTICLE, entry.url)
    opp = build_record(source, entry, parsed, fetched_at=NOW, today=TODAY)
    assert opp.registration_deadline == date(2026, 12, 20)
    assert opp.submission_deadline == date(2027, 1, 31)
    assert opp.registration_deadline < opp.submission_deadline


def test_every_populated_field_carries_the_page_it_came_from():
    source = spec()
    entry = Entry(url="https://demo.example.org/list/9.html", title="春季创作大赛启事")
    opp = build_record(
        source, entry, get_adapter("html_list").detail(source, ARTICLE, entry.url), fetched_at=NOW
    )
    evidence = opp.verification.field_evidence
    for field in ("registration_deadline", "submission_deadline", "organizers", "entry_fee"):
        assert field in evidence, field
        assert evidence[field].source_url.startswith("https://demo.example.org/")


def test_a_deadline_without_a_label_stays_a_quoted_note():
    source = spec()
    body = '<div class="article"><p>报名与投稿统一截止 2026年12月30日，逾期不候</p></div>'
    entry = Entry(url="https://demo.example.org/list/7.html", title="摄影征集")
    parsed = get_adapter("html_list").detail(source, body, entry.url)
    opp = build_record(source, entry, parsed, fetched_at=NOW, today=TODAY)
    assert opp.registration_deadline is None
    assert opp.submission_deadline is None
    assert opp.deadline_note and "2026年12月30日" in opp.deadline_note


def test_the_stable_id_follows_the_url_not_the_title():
    first = stable_id("demo", "https://demo.example.org/list/9.html")
    retitled = stable_id("demo", "https://demo.example.org/list/9.html")
    moved = stable_id("demo", "https://demo.example.org/list/10.html")
    assert first == retitled and first != moved


def test_an_unreachable_page_is_not_a_cancelled_event():
    assert (
        derive_status(
            TODAY,
            published=None,
            registration_deadline=None,
            submission_deadline=None,
            event_end=None,
        )
        == "unknown"
    )
    assert (
        derive_status(
            TODAY,
            published=None,
            registration_deadline=None,
            submission_deadline=date(2026, 12, 20),
            event_end=None,
        )
        == "open"
    )
    assert (
        derive_status(
            TODAY,
            published=None,
            registration_deadline=None,
            submission_deadline=date(2026, 11, 1),
            event_end=None,
        )
        == "closed"
    )


def _opp(**overrides):
    source = spec()
    default = Entry(url="https://demo.example.org/list/9.html", title="春季创作大赛启事")
    entry = overrides.pop("entry", default)
    parsed = overrides.pop("parsed", get_adapter("html_list").detail(source, ARTICLE, entry.url))
    return build_record(source, entry, parsed, fetched_at=NOW, today=TODAY)


def test_a_complete_record_passes_the_gate_with_a_good_grade():
    opp = _opp()
    final, grade, publishable, reasons = verify(
        opp, spec_grade="A", today=TODAY, detail_fetched=True
    )
    assert publishable is True, reasons
    assert grade in {"A", "B"}
    assert final.verification.review_note == "all checks passed"


def test_a_listing_only_record_is_downgraded_and_held_when_it_has_no_date():
    source = spec()
    entry = Entry(url="https://demo.example.org/list/3.html", title="无日期公告")
    opp = build_record(source, entry, None, fetched_at=NOW, today=TODAY)
    _final, grade, publishable, reasons = verify(
        opp, spec_grade="A", today=TODAY, detail_fetched=False
    )
    assert grade in {"C", "D"}
    assert publishable is False
    assert "grade_d_source" in reasons or "unactionable_c_grade" in reasons


def test_conflicting_deadlines_block_publication():
    source = spec()
    entry = Entry(url="https://demo.example.org/list/9.html", title="倒序日期大赛")
    parsed = get_adapter("html_list").detail(
        source,
        '<div class="article"><p>报名截止：2027年3月1日</p>'
        "<p>作品截稿日期：2026年12月1日</p></div>",
        entry.url,
    )
    opp = build_record(source, entry, parsed, fetched_at=NOW, today=TODAY)
    _final, _grade, publishable, reasons = verify(
        opp, spec_grade="A", today=TODAY, detail_fetched=True
    )
    assert publishable is False
    assert "conflicting_deadlines" in reasons


def test_the_same_notice_on_two_sites_becomes_one_record_with_an_alternate():
    mine = _opp()
    other = spec(
        id="mirror",
        allowed_hosts=["mirror.example.org"],
        entry_urls=["https://mirror.example.org/list/index.html"],
        detail_path_prefixes=["/list/"],
        homepage="https://mirror.example.org/",
    )
    entry = Entry(url="https://mirror.example.org/list/9.html", title="春季创作大赛启事")
    theirs = build_record(
        other,
        entry,
        get_adapter("html_list").detail(other, ARTICLE, entry.url),
        fetched_at=NOW,
        today=TODAY,
    )
    assert is_duplicate(mine, theirs)
    merged = merge_alternate(mine, theirs)
    assert [a.canonical_url for a in merged.alternates] == [theirs.source.canonical_url]
    assert merged.title == mine.title


def test_markdown_rows_read_the_table_and_the_detail_keys():
    source = spec(
        adapter="md_table",
        adapter_config={
            "table_sections": ["Events"],
            "columns": ["event", "dates", "deadline"],
            "max_rows": 10,
        },
    )
    page = (
        "# Season\n\n## Events\n\n"
        "| Event | Dates | Deadline |\n| --- | --- | --- |\n"
        "| [Winter Jam](https://demo.example.org/events/winter.md) "
        "| Jan 9 - 11, 2027 | Dec 20, 2026 |\n"
    )
    rows = get_adapter("md_table").entries(source, page, "https://demo.example.org/season.md")
    assert rows[0].title == "Winter Jam"
    assert rows[0].fields["submission_deadline"] == "Dec 20, 2026"
    detail = "# Winter Jam\n\n- **Dates:** Jan 9 - 11, 2027\n- **Status:** Upcoming\n"
    parsed = get_adapter("md_table").detail(source, detail, rows[0].url)
    assert parsed.title == "Winter Jam"
    assert not parsed.body.startswith("#")


def test_a_markdown_url_that_serves_html_is_not_mined_as_markdown():
    source = spec(
        adapter="md_table",
        adapter_config={"table_sections": ["Events"], "columns": ["event", "dates"]},
    )
    parsed = get_adapter("md_table").detail(
        source, "<!doctype html><html><body>Hello</body></html>", "https://demo.example.org/x.md"
    )
    assert parsed.body == ""
