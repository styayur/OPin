"""Distinguish discovery hints from application evidence in every export."""

import csv
import json
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from crawler.adapters.programmes import ProgrammeAdapter, programme_detail
from crawler.availability import LABELS, availability, date_context, explanation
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


@pytest.mark.parametrize("suffix", ["+0530", "-0730", "+05:30", "-07:30", "Z"])
def test_explicit_offsets_keep_the_original_notation(suffix):
    row = _article(f"<div class='article'>截稿日期:2027-01-18T09:30{suffix}</div>")
    context = date_context(row, "submission_deadline")
    assert context["timezone_basis"] == "stated"
    assert context["stated_timezone"] == suffix


def retained_rows():
    from crawler.adapters.programmes import entries_from
    from crawler.availability import instant, reviewed_listing

    receipt = reviewed_listing()
    stamp = instant(receipt["observed_at"])
    source = next(s for s in load_registry().enabled_sources() if s.id == "esa")
    data = {
        "title": "Training Current Opportunities",
        "table": [receipt["columns"], *[r["cells"] for r in receipt["entries"]]],
        "links": [[r["target"], r["cells"][4]] for r in receipt["entries"]],
    }
    for entry in entries_from("esa", receipt["source_url"], data):
        row = build_record(source, entry, programme_detail(entry), fetched_at=stamp)
        row.source.last_verified_at = stamp
        yield row, stamp


@pytest.fixture
def historical_listing():
    from crawler.availability import LISTING_FIELDS

    row, stamp = next(retained_rows())
    for key in LISTING_FIELDS:
        del row.verification.field_evidence[key]
    # Recreate the legacy flattened representation independently of future
    # live snapshots. A later page check has no new status-cell observation.
    later = stamp + timedelta(days=3)
    row.source.last_verified_at = row.source.last_seen_at = row.verification.reviewed_at = later
    return row, later + timedelta(minutes=1)


@pytest.mark.parametrize("change", ["negative", "prefix", "kind", "date", "retimed", "drop"])
def test_review_rejects_a_tampered_historical_listing(change, historical_listing):
    from tools.score import proof_digest, regressions

    record, now = historical_listing
    data = json.loads(build_dataset([record], generated_at=now.isoformat(), counts={}))
    row = data["items"][0]
    assert row["id"] + " review change in proof" not in regressions(data)
    previous = proof_digest(row)
    evidence = row["verification"]["field_evidence"]
    cell = evidence["listing_status"]
    cell["observed_at"] = row["verification"]["reviewed_at"]
    if change == "negative":
        cell["excerpt"] = cell["excerpt"].removesuffix("Open") + "Not Open"
    elif change == "prefix":
        cell["excerpt"] = cell["excerpt"].replace(row["title"], "Other " + row["title"])
    elif change == "kind":
        cell["excerpt"] = cell["excerpt"].replace("Training course", "Other activity")
    elif change == "date":
        cell["excerpt"] = cell["excerpt"].replace("March 2027", "March 2028")
    elif change == "drop":
        del evidence["listing_status"]
    assert not availability(Opportunity.model_validate(row), now)["verified_open"]
    assert proof_digest(row) != previous
    assert row["id"] + " review change in proof" in regressions(data)


@pytest.mark.parametrize("text", ["Not Open", "Reopened Open", "Open now", "Other Open"])
def test_a_new_timetable_needs_exact_cells(text):
    row = observed("esa")
    record = row.verification.field_evidence["listing_status"]
    record.excerpt = record.excerpt.removesuffix("Open") + text
    assert not availability(row, NOW)["verified_open"]


def test_structured_timetable_replays_the_independently_observed_cells():
    from tools.score import proof_digest, reviewed_proof

    with Path("tests/reviewed.csv").open(encoding="utf8") as stream:
        labels = {label["id"]: label for label in csv.DictReader(stream)}
    rows = list(retained_rows())
    assert len(rows) == 3
    for row, stamp in rows:
        item = public_dict(row)
        expected = reviewed_proof(labels[row.id], item)
        assert proof_digest(item) == expected
        assert availability(row, stamp)["verified_open"]
        assert not availability(row, stamp + timedelta(days=4))["verified_open"]
        row.verification.field_evidence["listing_state"].excerpt = "Not Open"
        assert proof_digest(public_dict(row)) != expected
        assert not availability(row, stamp)["verified_open"]


@pytest.mark.parametrize("hour,offset,basis", [(10, 14, "deadline_only"), (13, -9, "expired")])
def test_day_cutoff_is_independent_of_the_callers_clock(hour, offset, basis):
    row = observed("amgen")
    utc = datetime(2027, 2, 2, hour, tzinfo=UTC)
    local = utc.astimezone(timezone(timedelta(hours=offset)))
    assert availability(row, local)["basis"] == availability(row, utc)["basis"] == basis


def test_source_observation_date_is_utc_in_every_view():
    row = observed("esa")
    for proof in row.verification.field_evidence.values():
        proof.observed_at = NOW.astimezone(timezone(timedelta(hours=-5)))
    info = availability(row, NOW)
    assert info["verified_open"]
    assert "2026-12-18 UTC" in explanation(row, info)
    assert "2026-12-17 UTC" not in detail_page(row, now=NOW).html


@pytest.mark.parametrize("origin", ["https://example.org/alien", "https://amgenscholars.com/other"])
def test_a_status_declaration_cannot_come_from_another_page(origin):
    row = observed("amgen")
    evidence = row.verification.field_evidence
    evidence["status"] = evidence["title"].model_copy(
        update={"source_url": origin, "excerpt": "Open"}
    )
    item = Opportunity.model_validate(public_dict(row))
    assert not availability(item, NOW)["verified_open"]
    assert availability(item, NOW)["declaration"] is None


def test_earlier_page_observation_cannot_verify_an_open_declaration():
    row = observed("esa")
    row.source.last_seen_at = NOW - timedelta(days=1)
    assert not availability(row, NOW)["verified_open"]


def test_a_started_window_is_no_longer_upcoming():
    row = observed("gsoc")
    now = row.registration_opens_at + timedelta(days=5)
    assert availability(row, now)["basis"] == "scheduled"


@pytest.mark.parametrize("field", ["registration_opens_at", "registration_deadline"])
@pytest.mark.parametrize("precision", ["month", "year"])
def test_partial_window_does_not_change_on_public_round_trip(field, precision):
    from crawler.site import _context

    item = observed("amgen")
    proofs = item.verification.field_evidence
    if field == "registration_deadline":
        item.submission_deadline = item.registration_deadline
        item.date_precision["submission_deadline"] = "date"
        proofs["submission_deadline"] = proofs[field].model_copy()
    setattr(item, field, date(2027, 1, 1))
    item.date_precision[field] = precision
    proofs[field] = proofs["registration_deadline"].model_copy(
        update={"excerpt": "January 2027" if precision == "month" else "2027"}
    )
    exported = Opportunity.model_validate(public_dict(item))
    info = availability(item, NOW)
    assert info == availability(exported, NOW)
    assert info["basis"] not in {"scheduled", "upcoming"}
    assert _context(item, info) == _context(exported, info)
    assert build_ics([item], generated_at=NOW.isoformat()) == build_ics(
        [exported], generated_at=NOW.isoformat()
    )


def test_a_neighbouring_url_cannot_inherit_an_open_declaration():
    row = observed("esa")
    row.source.canonical_url = "https://education.esa.int/apply-for-neighbouring-course"
    assert not availability(row, NOW)["verified_open"]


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
    from tools.score import regressions

    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    row = next(x for x in data["items"] if x["source"]["source_id"] == "amgen")
    data["quality"][row["id"]]["availability"]["verified_open"] = True
    data["counts"]["verified_open"] += 1
    issues = []
    check_availability(issues, data)
    assert row["id"] + ": availability does not match evidence" in issues
    assert "unsupported verified opening count" in issues
    assert row["id"] + " availability mismatch" in regressions(data)
    assert "unsupported verified opening count" in regressions(data)


@pytest.fixture
def historical_site(historical_listing, tmp_path, monkeypatch):
    from crawler.site import _list_page
    from tools import check_site

    monkeypatch.setattr(check_site, "SITE", tmp_path)
    row, stamp = historical_listing
    data = json.loads(
        build_dataset([row], generated_at=stamp.isoformat(), counts={"verified_open": 0})
    )
    detail = tmp_path / "opportunity" / row.id / "index.html"
    detail.parent.mkdir(parents=True)
    detail.write_text(detail_page(row, now=stamp).html, encoding="utf8")
    for relative in (
        "index.html",
        "open.html",
        f"source/{row.source.source_id}/index.html",
        *[f"category/{category}/index.html" for category in row.categories],
    ):
        page = _list_page(
            "", [row], now=stamp, depth=relative.count("/"), intro="", active="", description=""
        )
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page.html, encoding="utf8")
    issues = []
    check_site.check_availability(issues, data)
    assert not issues
    return data, detail


@pytest.mark.parametrize(
    "relative",
    ["index.html", "open.html", "source/esa/index.html", "category/research_academic/index.html"],
)
def test_card_gate_rejects_a_fabricated_open_badge(relative, historical_site):
    from tools import check_site

    target = check_site.SITE / relative
    data, _ = historical_site
    markup = target.read_text(encoding="utf8")
    assert 'data-basis="deadline_only"' in markup
    forged = (
        markup.replace('data-basis="deadline_only"', 'data-basis="declared_open"', 2)
        .replace("badge-unknown", "badge-open", 1)
        .replace(LABELS["deadline_only"], LABELS["declared_open"], 1)
    )
    target.write_text(forged, encoding="utf8")
    issues = []
    check_site.check_availability(issues, data)
    assert any(relative in message for message in issues)


@pytest.mark.parametrize(
    "before,after", [("badge-unknown", "badge-open"), ("2026-12-18 UTC", "2026-12-25 UTC")]
)
def test_detail_gate_rejects_a_fabricated_timestamp_or_style(before, after, historical_site):
    from tools import check_site

    data, target = historical_site
    uid = data["items"][0]["id"]
    markup = target.read_text(encoding="utf8")
    assert before in markup
    forged = markup.replace(before, after, 1)
    target.write_text(forged, encoding="utf8")
    issues = []
    check_site.check_availability(issues, data)
    assert any(uid in message for message in issues)
