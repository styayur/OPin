"""A public notice is actionable only while a required condition is supported."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from crawler import tokyo
from crawler.actionability import coverage, grouped
from crawler.cognition import describe
from crawler.eligibility import decide
from crawler.nexus import Index, Record, moment

NOW = moment("2026-12-30T16:30:00+00:00")


def edition():
    row = Record(
        id=tokyo.TARGET,
        title="Amgen Scholars 2027 — The University of Tokyo (Japan)",
        source="amgen",
        url=tokyo.HOST_LISTING,
        deadline="2027-02-01",
        kind="scholarship_grant",
        evidence={},
    )
    page = dict(
        url=tokyo.URL,
        observed=NOW.isoformat(),
        sha256="a" * 64,
        rows=[dict(edition="2027", checks=list(tokyo.CHECKS))],
    )
    return row, page


def test_host_supplement_requires_the_correct_listing_and_current_call():
    row, page = edition()
    with pytest.raises(ValueError):
        tokyo.attach([row], page | {"url": "https://example.org/"})
    with pytest.raises(ValueError):
        tokyo.attach([row.model_copy(update={"title": "Amgen 2026"})], page)
    with pytest.raises(ValueError):
        tokyo.project('<div id="contents">2027 Program Start my application</div>')
    row.deadline = "2027-01-31"
    tokyo.attach([row], page)
    c = coverage(row, describe(row), NOW)
    assert c["conflict"] and not c["actionable"]


def test_school_location_is_not_citizenship_and_waiver_does_not_clear_other_gaps():
    row, page = edition()
    tokyo.attach([row], page)
    assert row.id == tokyo.TARGET and row.deadline == tokyo.END
    semantic = describe(row)
    c = coverage(row, semantic, NOW)
    assert c["level"] == 4 and c["actionable"] and c["verified_personal_actionable"]
    assert c["funding_evidence"] and c["materials"] and not c["cost"]
    assert c["unknown"] and c["undergraduate_path"] and c["apply"]
    result = decide(row, semantic, {"nationality": "CN", "english_medium": "yes"}, NOW)
    assert result["overall"] == "partial" and "study_country" in result["review"]
    assert "ielts" not in result["missing"]
    assert decide(row, semantic, {"degree": "master"}, NOW)["overall"] == "ineligible"
    assert not coverage(row, semantic, NOW + timedelta(hours=36))["actionable"]


def test_waivers_preferences_and_guards_cannot_inflate_the_intersection():
    row, page = edition()
    tokyo.attach([row], page)
    condition = dict(op="in", field="degree", values=["master"], evidence="For master's students")
    unknown = dict(op="unknown", field="approval", evidence="Approval procedure unclear")
    sem = describe(row)
    for rule in [
        None,
        {"op": "if", "args": [condition, unknown]},
        condition | {"conflict": True},
        condition | {"evidence": " "},
        condition | {"field": "funding"},
        condition | {"expires": NOW.isoformat()},
        {"op": "unrestricted", "field": "nationality", "evidence": "Any nationality"},
    ]:
        assert not coverage(row, sem | {"required": rule, "preferences": [condition]}, NOW)[
            "actionable"
        ]
    rule = {"op": "all", "args": [{"op": "not", "args": [condition]}, unknown]}
    result = decide(row, sem | {"required": rule}, {"degree": "bachelor"}, NOW)
    assert result["overall"] == "partial"
    assert result["trace"][0]["locator"] == "required.args.0.args.0.evidence"


def test_every_single_valued_group_has_the_same_population():
    index = Index.read()
    data = json.loads(Path("docs/api/v1/semantics.json").read_bytes())
    now = moment(index.generated)
    report = grouped(index, data, now)
    totals = report["totals"]
    for k, cells in report["cross"].items():
        if k not in {"discipline", "region"}:
            assert sum(r["n"] for r in cells.values()) == len(index.items)
            assert sum(r["actionable"] for r in cells.values()) == totals["actionable"]["n"]
    assert totals["verified"]["requirements"] == totals["actionable"]["n"]
    with pytest.raises(ValueError):
        grouped(index, data | {"generated": ""}, now)
