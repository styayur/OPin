"""Rolling research scholarships must agree with a linked form and the checked terms."""

from datetime import UTC, datetime

import pytest

from crawler import sydney
from crawler.actionability import coverage
from crawler.cognition import describe
from crawler.eligibility import decide
from tools.intake import project, registry, requests_for
from tools.nexus import from_row


@pytest.mark.parametrize("key", ["copper", "thales"])
def test_rolling_offers_and_research_degree(key):
    now = datetime(2026, 12, 30, 16, 42, tzinfo=UTC)
    url, form, title = sydney.PAGES[key]
    feed = registry()[sydney.SOURCE]
    assert [u for u, _ in requests_for(sydney.SOURCE, feed[0], feed[2])] == list(sydney.URLS)
    clauses = " ".join([*sydney.SHARED, *sydney.LIMITS[key]])
    html = (
        "<table><tr><th>Value</th><th>Eligibility</th><th>Open date</th><th>Close date</th></tr>"
        "<tr><td>Indexed</td><td>Research</td><td>On- going</td><td>Ongoing</td></tr></table>"
        f'<div>{title} {clauses} <a href="{form}">Apply</a></div>'
    )
    for invalid in (
        html.replace(form, "https://example.org"),
        html.replace("Ongoing", "June"),
        html.replace("Eligibility", "Information"),
        html + "<p>Applications closed</p>",
    ):
        with pytest.raises(ValueError):
            project(sydney.SOURCE, invalid)
    (raw,) = project(sydney.SOURCE, html)
    page = dict(observed=now.isoformat(), sha256="b" * 64, url=url, rows=[raw])
    row = from_row(sydney.SOURCE, raw, page, now)
    semantic = describe(row)
    c = coverage(row, semantic, now)
    assert c["actionable"] and c["funding_evidence"] and c["apply"] and not c["cost"]
    school = dict(degree="bachelor", enrollment="graduate", target_degree="phd")
    assert decide(row, semantic, school, now)["overall"] == "partial"
    wrong = decide(row, semantic, school | {"target_degree": "bachelor"}, now)
    assert wrong["overall"] == "ineligible"
    assert all(t["field"] != "degree" for t in wrong["trace"])
    if key == "thales":
        item = row.evidence["detail"]["money"][-1]
        assert item["kind"] == "reimbursement" and item["max"] == 5000
        assert row.evidence["detail"]["money"][0]["min"] is None


def test_student_application_and_destination_preference():
    now = datetime(2026, 12, 30, 16, 42, tzinfo=UTC)
    raw = {
        "award": "copper",
        "window": "ongoing",
        "terms": ["eligibility", "selection", "value", "portal"],
    }
    page = dict(observed=now.isoformat(), sha256="f" * 64, url=sydney.URLS[0], rows=[raw])
    row = sydney.record(page)
    s = describe(row)
    assert decide(row, s, {"applicant": "company"}, now)["overall"] == "ineligible"
    decision = decide(row, s, {"target_country": "JP", "applicant": "individual"}, now)
    assert decision["overall"] == "partial"
    assert any(
        t["role"] == "preference" and t["field"] == "target_country" and t["state"] == "FALSE"
        for t in decision["trace"]
    )
