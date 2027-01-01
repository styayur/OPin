"""Synthetic structures for verified registration, programme scopes and sparse records."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler import details, summer
from crawler.cognition import Semantic, decide, describe
from crawler.nexus import classify
from tools import intake, nexus

NOW = datetime(2026, 12, 30, 16, tzinfo=UTC)


def capture(url, rows, seconds=0):
    return dict(
        url=url, rows=rows, observed=(NOW + timedelta(seconds=seconds)).isoformat(), sha256="a" * 64
    )


def vsrp():
    clauses = " ".join(v[0] for v in details.VSRP.values())
    guide = (
        f"<main>Entry Requirements Documents Required {clauses}"
        '<a href="/internship/search">Projects</a></main>'
    )
    catalog = (
        f'<main><h1>Find a Project</h1><span class="search-result-count">1</span>'
        f'<a href="{details.KAUST_LIST}/project/example" data-publish-date="2026-11-01T10:00:00">'
        "<h4>Marine Propulsion</h4><p>Private background information</p></a></main>"
    )
    return guide, catalog


def kaust():
    guide, catalog = vsrp()
    pages = [
        capture(details.KAUST_GUIDE, details.kaust_page(guide), -2),
        capture(details.KAUST_LIST, details.kaust_page(catalog)),
    ]
    return next(details.kaust_records(pages, nexus.uid))


def test_rolling_requires_the_guide_and_the_complete_matched_directory():
    guide, catalog = vsrp()
    for body in (
        guide.replace("All year round", "Later"),
        guide.replace("Documents Required", "Previous cycle"),
        guide.replace("</main>", "Applications are closed</main>"),
        catalog.replace(">1<", ">2<"),
        catalog.replace("admissions.kaust.edu.sa", "unrelated.example"),
    ):
        with pytest.raises(ValueError):
            details.kaust_page(body)
    row = kaust()
    assert classify(row, NOW) == "verified"
    assert classify(row, NOW + timedelta(hours=36)) == "radar"
    assert "Private background" not in row.model_dump_json()
    semantic = describe(row)
    Semantic.model_validate(semantic)
    assert {"individual", "bachelor", "full", "free", "waiver", "marine"} <= set(semantic["flags"])
    assert any(f["field"] == "apply_url" and f["value"] == row.url for f in semantic["facts"])
    assert any("1,000" in f for f in semantic["funding"])
    assert any("passport" in f.lower() for f in semantic["materials"])
    assert semantic["costs"] == ["No application fee"]


def test_application_profile_alternatives_waiver_and_score_scale():
    row = kaust()
    meta = describe(row)
    base = dict(
        degree="bachelor",
        enrollment="enrolled",
        study_year=3,
        kaust_affiliation="no",
        gpa=3.3,
        ielts=5.0,
    )

    def state(**fields):
        return decide(row, meta, base | fields, NOW)["overall"]

    assert state(kaust_affiliation="yes") == "ineligible"
    assert state(study_year=2) == "ineligible"
    assert state(gpa_scale=4) == "ineligible"
    assert state(gpa_scale=4, gpa=3.8) == "partial"
    assert state(gpa_scale=100) == "partial"
    assert state(degree="master", study_year=1) == "partial"
    assert state(enrollment="graduate", study_year=1) == "partial"
    assert state(degree="phd") == "ineligible"
    assert decide(row, meta, base, NOW + timedelta(hours=36))["overall"] == "unknown"


def summer_pages(key):
    pages = []
    for i, url in enumerate(summer.URLS[key]):
        html = " ".join(summer.EDITION[url].values())
        if key == summer.WHOI:
            title = ["Summer Student Fellowship", "Admissions", "FAQs"][i]
            html = f"<title>{title} | Woods Hole Oceanographic Institution</title><p>{html}</p>"
            if i == 1:
                html += f'<a href="{summer.PORTAL}">Apply</a>'
        pages.append(capture(url, intake.project(key, html), i - 2))
    return pages


def test_whoi_requires_synchronised_edition_deadline_and_individual_paths():
    pages = summer_pages(summer.WHOI)
    with pytest.raises(ValueError):
        summer.whoi_record(pages[:-1])
    with pytest.raises(ValueError):
        summer.whoi_record(pages[::-1])
    row = summer.whoi_record(pages)
    assert classify(row, NOW) == "verified"
    assert classify(row, NOW + timedelta(days=42)) == "archive"
    meta = describe(row)
    Semantic.model_validate(meta)
    assert {"individual", "international", "marine", "summer", "bachelor", "stipend"} <= set(
        meta["flags"]
    )
    assert not meta["costs"] and "free" not in meta["flags"]
    assert any("later" in m for m in meta["materials"])
    assert decide(row, meta, {"degree": "master"}, NOW)["overall"] == "ineligible"
    assert decide(row, meta, {"graduate_before_start": "yes"}, NOW)["overall"] == "ineligible"
    assert (
        decide(row, meta, {"degree": "bachelor", "nationality": "CN"}, NOW)["overall"] == "partial"
    )
    assert next(f for f in meta["facts"] if f["field"] == "stipend")["url"] == pages[-1]["url"]


def test_hku_target_year_is_not_an_exclusion_or_early_opening():
    row = summer.hku_record(summer_pages(summer.HKU)[0])
    assert row.status == "upcoming" and classify(row, NOW) == "radar"
    assert classify(row, NOW + timedelta(days=8)) == "radar"
    meta = describe(row)
    assert decide(row, meta, dict(study_year=2), NOW)["overall"] == "unknown"
    assert any("HKD 300" in text for text in meta["costs"])
    assert any("subject to budget" in text for text in meta["funding"])


def test_ukri_host_country_is_not_personal_citizenship():
    preview = "You must be based at a UK research organisation eligible for NERC funding."

    def item(line):
        html = f"""
        <article><h3><a href="https://www.ukri.org/opportunity/ocean/">Ocean</a></h3>
        <div class="entry-content"><p>{line}</p></div><dl>
        <dt>Opportunity status:</dt><dd>Open</dd>
        <dt>Opening date:</dt><dd>15 December 2026</dd>
        <dt>Closing date:</dt><dd>Open - no closing date</dd>
        <dt>Total fund:</dt><dd>£1,000,000</dd></dl></article>"""
        (raw,) = intake.project("ukri", html)
        return nexus.from_row("ukri", raw, capture(intake.registry()["ukri"][0], [raw]), NOW)

    row = item(preview)
    semantic = describe(row)
    assert decide(row, semantic, dict(nationality="US"), NOW)["overall"] == "unknown"
    assert decide(row, semantic, dict(institution_country="US"), NOW)["overall"] == "ineligible"
    assert decide(row, semantic, dict(institution_country="GB"), NOW)["overall"] == "partial"
    assert "Programme budget: £1,000,000" in semantic["funding"]
    assert "stipend" not in semantic["flags"]
    assert describe(item(preview + " Exceptions apply."))["required"] is None
    assert describe(item("UK based applicants preferred."))["required"] is None
    assert classify(item("Applications are suspended."), NOW) == "radar"


def test_nlnet_requires_matching_date_active_form_and_call():
    html = """
    <a href="/news/2026/20261103-call.html">Submit your proposals. Next deadline January 3, 2027</a>
    <h2>Next deadline: January 3 rd 2027 12:00 CET (noon)</h2>
    <p>Through this form you can request financial support for your project.</p>
    <p>Software, hardware and content must be released under open licences</p>
    <form action="request-submit.cgi"><input type="submit" value="Submit proposal!"></form>
    """

    def item(body):
        (raw,) = intake.project("nlnet", body)
        return nexus.from_row("nlnet", raw, capture(intake.registry()["nlnet"][0], [raw]), NOW)

    assert classify(item(html), NOW) == "verified"
    assert classify(item(html.replace('type="submit"', 'type="submit" disabled')), NOW) == "radar"
    assert classify(item(html.replace("3, 2027", "5, 2027")), NOW) == "radar"
    assert classify(item(html + "<p>Applications are closed.</p>"), NOW) == "radar"


def test_new_endpoint_review_cannot_expand_hosts_or_skip_pages():
    config = json.loads(Path("sources/aperture.json").read_bytes())
    for key in (*summer.URLS, details.KAUST):
        url, _, limit = intake.registry()[key]
        assert len(list(intake.requests_for(key, url, limit))) + 1 == limit
    config["feeds"][details.KAUST][0] = "https://unrelated.example/"
    with pytest.raises(ValueError):
        details.check_registry(config)


def test_proofs_have_the_same_order_after_sorted_json_round_trip():
    # The publisher canonicalizes keys. A receipt's insertion order is not evidence.
    row = kaust()
    decoded = type(row).model_validate_json(json.dumps(row.model_dump(), sort_keys=True))
    assert describe(row) == describe(decoded)


def test_2027_response_specific_research_statement_and_optional_reference():
    pages = summer_pages(summer.WHOI)
    pages[1]["sha256"] = summer.WHOI_ADMISSIONS_2027
    row = summer.whoi_record(pages)
    doc = row.evidence["detail"]
    assert doc["observed"] == pages[1]["observed"]
    assert [(m["kind"], m["status"]) for m in doc["materials"]][-3:] == [
        ("references", "required"),
        ("other", "required"),
        ("references", "optional"),
    ]
    extra = next(f for f in describe(row)["facts"] if "Five research" in f["value"])
    assert extra["url"] == pages[1]["url"] and extra["expires"] == doc["expires"]
    pages[1]["sha256"] = "e" * 64
    changed = summer.whoi_record(pages)
    assert len(changed.evidence["detail"]["materials"]) == len(doc["materials"]) - 2
    assert changed.expires == row.expires


def test_2027_material_anchors_refresh_independently():
    url = summer.URLS[summer.WHOI][1]
    terms = " ".join(summer.EDITION[url].values())
    html = (
        "<title>Admissions | Woods Hole Oceanographic Institution</title>"
        f'<a href="{summer.PORTAL}">Apply</a> {terms} '
        "Research statement questions - Short essay questions within the application "
    )
    extra = "you may submit the name of one additional recommender for a maximum of 3"
    for questions, optional in [(4, True), (5, False), (5, True), (6, False)]:
        stats = {}
        body = html + " (200 words max) " * questions + (extra if optional else "")
        rows = intake.project(summer.WHOI, body, stats=stats)
        pages = summer_pages(summer.WHOI)
        pages[1].update(rows=rows, **stats)
        terms = summer.whoi_record(pages).evidence["detail"]["materials"]
        assert any("Five research" in m["label"] for m in terms) == (questions == 5)
        assert any(m["status"] == "optional" for m in terms) == optional
