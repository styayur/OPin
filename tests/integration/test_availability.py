"""Distinguish discovery hints from application evidence in every export."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from crawler.adapters.programmes import ProgrammeAdapter, programme_detail
from crawler.availability import LABELS, availability, date_context
from crawler.models.opportunity import Opportunity
from crawler.publish import build_dataset, build_ics, build_rss, public_dict
from crawler.record import build_record
from crawler.site import detail_page
from crawler.sources import load_registry
from tests.integration.test_release import NOW, PROGRAMMES
from tests.unit.test_publish import SITE, _article


def observed(key):
    spec = next(s for s in load_registry().enabled_sources() if s.id == key)
    body = "<main><h1>Applications</h1>" + PROGRAMMES[key] + "</main>"
    (entry,) = ProgrammeAdapter().entries(spec, body, spec.entry_urls[0])
    row = build_record(spec, entry, programme_detail(entry), fetched_at=NOW)
    row.source.last_verified_at = NOW
    return row


@pytest.mark.parametrize(
    "source,basis,zone",
    [
        ("amgen", "deadline_only", None),
        ("cern", "deadline_only", "Geneva Time"),
        ("doe", "scheduled", "ET"),
        ("esa", "declared_open", "CET"),
        ("gsoc", "upcoming", "UTC"),
    ],
)
def test_application_evidence_agrees_across_exports(source, basis, zone):
    row = observed(source)
    stamp = NOW.isoformat()
    data = json.loads(build_dataset([row], generated_at=stamp, counts={}))
    info = data["quality"][row.id]["availability"]
    assert info["basis"] == basis
    assert info["verified_open"] == (basis == "declared_open")
    assert info["dates"]["registration_deadline"]["stated_timezone"] == zone
    rss = build_rss([row], site_url=SITE, generated_at=stamp)
    calendar = build_ics([row], generated_at=stamp).replace("\r\n ", "")
    detail = detail_page(row, now=NOW).html
    assert f'data-basis="{basis}"' in detail
    assert f"<opind:availability>{basis}</opind:availability>" in rss
    assert f"X-OPIN-AVAILABILITY:{basis}" in calendar
    assert all(LABELS[basis] in output for output in (detail, rss, calendar))
    if source == "amgen":
        assert info["dates"]["registration_deadline"]["timezone_basis"] == "not_stated"
        assert row.registration_deadline == date(2027, 2, 1)
        assert "DTSTART;VALUE=DATE:20270201" in calendar and "DTSTART:" not in calendar
        assert "STATUS:TENTATIVE" in calendar
        assert all("Asia/Tokyo" not in output for output in (detail, rss, calendar))


@pytest.mark.parametrize(
    "change",
    ["stale", "next_verification", "new_title", "updated", "expired", "unavailable", "offline"],
)
def test_old_declaration_cannot_promote_another_cycle(change):
    row = observed("esa")
    now = NOW
    assert availability(row, now)["verified_open"]
    if change == "stale":
        now += timedelta(hours=72)
    elif change == "next_verification":
        now += timedelta(hours=1)
        row.verification.reviewed_at = row.source.last_verified_at = now
    elif change == "new_title":
        row.title += " 2028"
    elif change == "updated":
        row.updated_at = NOW + timedelta(hours=1)
    elif change == "expired":
        now = row.registration_deadline
    elif change == "unavailable":
        row.source.health = "unavailable"
    else:
        row.source.last_verified_at = row.verification.reviewed_at = None
    info = availability(row, now)
    assert not info["verified_open"]
    assert not info["declaration"] or not info["declaration"]["applies_to_snapshot"]
    if change in {"expired", "unavailable"}:
        assert info["basis"] == change
    if change in {"next_verification", "new_title", "updated"}:
        assert info["basis"] == "deadline_only"


def test_padded_month_cannot_expire_on_the_first_day_or_change_on_export():
    record = _article("<div class='article'>作品截稿日期：2027年1月</div>")
    now = datetime(2027, 1, 20, tzinfo=UTC)
    assert record.date_precision["submission_deadline"] == "month"
    exported = Opportunity.model_validate(public_dict(record))
    assert availability(record, now)["basis"] == "unknown"
    assert availability(exported, now) == availability(record, now)
    assert "BEGIN:VEVENT" not in build_ics([record], generated_at=now.isoformat())


@pytest.mark.parametrize("change", ["deadline", "missing_row", "cross_origin", "changed_course"])
def test_a_status_cell_needs_its_own_title_deadline_and_source(change):
    item = observed("esa")
    proof = item.verification.field_evidence["listing_status"]
    if change == "deadline":
        item.registration_deadline += timedelta(days=365)
    elif change == "missing_row":
        proof.excerpt = "Open"
    elif change == "cross_origin":
        proof.source_url = "https://example.org/"
    else:
        proof.excerpt = proof.excerpt.replace("Space Course", "Previous Course")
    info = availability(item, NOW)
    assert info["declaration"] is None and not info["verified_open"]
    assert info["basis"] == "deadline_only"


def test_inferred_zone_is_separate_from_a_stated_time_zone():
    row = observed("cern")
    row.verification.field_evidence["registration_deadline"].excerpt = "Before 03/03/2027 at 23:59"
    context = date_context(row, "registration_deadline")
    assert context["stated_timezone"] is None and context["timezone_basis"] == "source_default"
    assert "Time zone assumed" in detail_page(row, now=NOW).html


def test_application_links_do_not_promote_a_generic_login():
    row = observed("amgen")
    row.source.application_url = "https://example.org/login"
    html = detail_page(row, now=NOW).html
    assert "example.org/login" not in html and "Check details at the source" in html
    row.source.health = "unavailable"
    assert 'class="cta"' not in detail_page(row, now=NOW).html
    assert "STATUS:CANCELLED" in build_ics([row], generated_at=NOW.isoformat())


def test_site_gate_catches_fabricated_assurance():
    from tools.check_site import check_availability

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    row = next(x for x in data["items"] if x["source"]["source_id"] == "amgen")
    data["quality"][row["id"]]["availability"]["verified_open"] = True
    data["counts"]["verified_open"] += 1
    issues = []
    check_availability(issues, data)
    assert row["id"] + ": availability does not match evidence" in issues
    assert "unsupported verified opening count" in issues
