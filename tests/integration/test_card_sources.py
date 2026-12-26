"""Synthetic listing cards. No network or reviewer samples."""

from datetime import UTC, date, datetime

import pytest

from crawler.adapters import get_adapter
from crawler.adapters.base import Parsed, resolve
from crawler.record import build_record, stable_id
from crawler.sources import load_registry
from crawler.verification.grading import decide

NOW = datetime(2026, 12, 26, 1, 2, tzinfo=UTC)
DATES = "2027.02.01 - 2027.03.28"
ORGANIZER = "示例大学"


def source(key):
    return next(s for s in load_registry().enabled_sources() if s.id == key)


def card(organizer="organizer： " + ORGANIZER):
    return (
        '<div class="compt-item">'
        '<a class="compt__title" href="/competitions/999">示例数据竞赛</a>'
        f'<div class="compt__sponsor-name">{organizer}</div>'
        f'<span class="cmp-date">competition date： {DATES}</span></div>'
    )


def build(html, detail=""):
    spec = source("datafountain")
    (entry,) = get_adapter(spec.adapter).entries(spec, html, spec.entry_urls[0])
    record = build_record(spec, entry, Parsed(entry.url, body=detail), fetched_at=NOW)
    return entry, record


def test_labelled_card_keeps_its_exact_origin_and_distinguishes_event_dates():
    entry, record = build(card())
    assert entry.fields["organizer"] == ORGANIZER
    assert entry.fields["date_range"] == DATES
    assert [(o.name, o.role) for o in record.organizers] == [(ORGANIZER, "organizer")]
    assert record.event_start == date(2027, 2, 1)
    assert record.event_end == date(2027, 3, 28)
    assert not record.registration_deadline and not record.submission_deadline
    for key in ("organizers", "event_start", "event_end"):
        proof = record.verification.field_evidence[key]
        assert proof.source_url == entry.listing_url != entry.url
        assert proof.observed_at == NOW
        assert proof.excerpt == (
            "organizer： " + ORGANIZER if key == "organizers" else "competition date： " + DATES
        )


@pytest.mark.parametrize(
    "label",
    [
        "sponsor： 示例大学",
        "co-organizer： 示例大学",
        "赞助商： 示例大学",
        "示例大学",
        "organizer： 未知",
        "organizer： TBD",
        "organizer： Unknown",
        "organizer： —",
        "organizer： Sponsor: Example University",
        "organizer： 赞助单位： 示例大学",
        "organizer： 待定",
        "organizer： ",
        "organizer： 见详情",
        "organizer： TBC",
        "organizer： Pending",
        "organizer： Not announced",
        "organizer： No information",
        "organizer： 主办单位待确认",
        "organizer： 无数据",
        "organizer： 详见官网",
        "organizer： 请关注后续公告",
    ],
)
def test_css_name_or_placeholder_cannot_establish_organizer(label):
    entry, record = build(card(label))
    assert not entry.fields.get("organizer")
    assert not record.organizers
    assert "organizers" not in record.verification.field_evidence


def test_conflicting_card_does_not_overwrite_the_detail_or_clear_publication():
    entry, record = build(card(), "主办单位：另一所大学")
    assert [org.name for org in record.organizers] == ["另一所大学"]
    proofs = record.verification.field_evidence
    assert proofs["organizers"].source_url == entry.url
    assert proofs["organizer_conflict"].source_url == entry.listing_url
    assert proofs["organizer_conflict"].excerpt == "organizer： " + ORGANIZER
    assert "conflicting_organizers" in decide(record, "B", [], today=NOW.date()).reasons


def test_agreeing_organizers_prefer_detail():
    entry, record = build(card(), "主办单位：" + ORGANIZER)
    assert [org.name for org in record.organizers] == [ORGANIZER]
    assert record.verification.field_evidence["organizers"].source_url == entry.url
    assert "organizer_conflict" not in record.verification.field_evidence


def test_multiple_role_nodes_or_unresolved_detail_never_promote_a_card():
    another = '<div class="compt__sponsor-name">organizer： 另一所大学</div>'
    entry, club = build(card().replace("<span", another + "<span"))
    assert not entry.fields.get("organizer") and not club.organizers
    _, unclear = build(card(), "主办方：待定")
    assert not unclear.organizers


@pytest.mark.parametrize(
    "dates",
    [
        DATES + " (extended to 2027.05.28)",
        DATES + ", 2027.06.01 - 2027.06.30",
        "2027.04.30 - 2027.02.15",
        "2027.02.29 - 2027.03.15",
        DATES + " (provisional)",
    ],
)
def test_unresolved_competition_period_cannot_publish_the_first_pair(dates):
    entry, record = build(card().replace(DATES, dates))
    assert not record.event_start and not record.event_end
    assert not record.registration_deadline and not record.submission_deadline
    proof = record.verification.field_evidence["event_period"]
    assert proof.source_url == entry.listing_url and proof.observed_at == NOW
    assert proof.state == "needs_review" and proof.excerpt == "competition date： " + dates
    assert "uncertain_event_period" in decide(record, "B", [], today=NOW.date()).reasons


def test_listing_uses_the_accepted_redirect_and_its_own_fetch_time(tmp_path, monkeypatch):
    from crawler import pipeline
    from crawler.storage.db import Database
    from tests.security.test_client import make_client

    spec = source("datafountain")
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    client = make_client(
        [
            (301, {"location": "/competitions/"}, b""),
            (200, {"content-type": "text/html", "etag": "other-page"}, card().encode()),
            (200, {"content-type": "text/html"}, b"<main>Competition details</main>"),
        ],
        hosts=set(spec.allowed_hosts),
    )
    db = Database(tmp_path / "db.sqlite3")
    try:
        result = pipeline.run([spec], db, client=client)
        assert not result.failed
        uid = stable_id(spec.id, "https://www.datafountain.cn/competitions/999")
        record = db.get_opportunity(uid)
        listing = db.document_state(spec.entry_urls[0])
        assert not listing.get("etag")
        for key in ("organizers", "event_start", "event_end"):
            proof = record.verification.field_evidence[key]
            assert proof.source_url == spec.entry_urls[0] + "/"
            assert proof.observed_at == datetime.fromisoformat(listing["fetched_at"])
    finally:
        db.close()


def test_a_redirect_to_a_detail_is_not_a_listing(tmp_path, monkeypatch):
    from crawler import pipeline
    from crawler.storage.db import Database
    from tests.security.test_client import make_client

    spec = source("datafountain")
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    client = make_client(
        [
            (301, {"location": "/competitions/123"}, b""),
            (200, {"content-type": "text/html"}, card().encode()),
        ],
        hosts=set(spec.allowed_hosts),
    )
    db = Database(tmp_path / "db.sqlite3")
    try:
        result = pipeline.run([spec], db, client=client)
        assert result.failed and result.outcomes[0].error == "unexpected_listing_page"
        assert not result.outcomes[0].discovered
    finally:
        db.close()


@pytest.mark.parametrize(
    "href",
    [
        "https://concepttoclinic.drivendata.org/",
        "https://concepttoclinic.drivendata.org/competitions/42/",
        "//concepttoclinic.drivendata.org/competitions/42/",
        "https://drivendata.org/competitions/42/",
        "https://www.drivendata.org.example.com/competitions/42/",
    ],
)
def test_discovery_needs_both_the_registered_host_and_path(href):
    spec = source("drivendata")
    url = spec.entry_urls[0]
    assert resolve(href, url, spec) is None
    html = (
        f'<div class="panel-container"><a class="image" href="{href}" title="Challenge"></a></div>'
    )
    assert not get_adapter(spec.adapter).entries(spec, html, url)


@pytest.mark.parametrize("host", ["events.mlh.io", "events.mlh.com", "www.mlh.com"])
def test_registered_multiple_hosts_remain_allowed(host):
    spec = source("mlh")
    url = f"https://{host}/events/sample.md"
    assert resolve(url, spec.entry_urls[0], spec) == url
    assert resolve("/events/sample.md", url, spec) == url


def test_unlabelled_period_survives_replay_but_cannot_date_an_event():
    entry, record = build(card().replace("competition date： ", ""))
    assert entry.fields["date_range"] == DATES
    assert "date_range_quote" not in entry.fields
    assert record.event_start is record.event_end is None
    assert record.registration_deadline is record.submission_deadline is None
