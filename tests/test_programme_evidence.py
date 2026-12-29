"""Field-level clocks, isolated policy failures and future replay boundaries."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from crawler.cognition import current_facets, decide, describe
from crawler.distribution import concentration, regions
from crawler.health import prior_attempts
from crawler.nexus import Index, Query, Record, moment
from crawler.programmes import GUIDES, attach, extract, verified_facts
from tools.intake import due, registry
from tools.nexus import derive, from_row

NOW = moment("2026-12-29T16:00:00+00:00")


def fixture(key):
    raw = "".join("<p>" + a + "</p>" for a, _ in GUIDES[key].values())
    return dict(
        rows=extract(key, raw), observed=NOW.isoformat(), sha256="a" * 64, url=registry()[key][0]
    )


def record(source, **kwargs):
    return Record(
        id="example-123",
        source=source,
        title="S-STEM call (S-STEM)",
        kind="grant",
        program="25-514",
        organizer="U.S. National Science Foundation",
        observed=(NOW - timedelta(hours=1)).isoformat(),
        expires=(NOW + timedelta(hours=48)).isoformat(),
        evidence={},
        url="https://example.org/fixture",
        **kwargs,
    )


def test_mixed_deadline_precisions_never_extend_a_specific_edition():
    row = record("simpler-grants", deadline="2027-03-02")
    expired = record("simpler-grants", deadline="2026-12-30")
    other = record("simpler-grants", deadline="2027-03-02")
    other.program = "26-503"
    attach("nsf-sstem", [row, expired, other], fixture("nsf-sstem"))
    assert not other.evidence and not expired.evidence
    s = describe(row)
    assert "individual" in s["excluded"]
    profile = {"applicant": "individual", "institution_country": "us"}
    assert decide(row, s, profile, NOW)["overall"] == "ineligible"
    assert decide(row, s, profile, NOW + timedelta(hours=36))["overall"] == "unknown"
    assert decide(row, s, profile, NOW - timedelta(seconds=1))["overall"] == "unknown"
    assert row.observed != (NOW.isoformat())


def test_mozilla_invited_round_does_not_reopen_submissions():
    page = fixture("mozilla-2027")
    row = from_row("mozilla-2027", page["rows"][0], page, NOW)
    assert row.status == "closed" and row.deadline.startswith("2026-12-17")
    assert "invited_deadline" in [d["event"] for d in describe(row)["dates"]]
    assert "full" not in describe(row)["flags"]
    changed = {"facts": {"deadline": "2028-01-01"}}
    with pytest.raises(ValueError):
        verified_facts("mozilla-2027", changed)


def test_independent_membership_and_project_scope():
    row = record("nlnet", deadline="2027-01-03T12:00:00+01:00")
    for key in ("nlnet-faq", "nlnet-guide"):
        attach(key, [row], fixture(key))
    s = describe(row)
    assert "individual" in s["flags"]
    assert (
        decide(row, s, {"applicant": "individual", "maintenance_only": "yes"}, NOW)["overall"]
        == "ineligible"
    )
    assert (
        decide(row, s, {"applicant": "individual", "maintenance_only": "no"}, NOW)["overall"]
        == "partial"
    )


def test_supplementary_benefits_never_imply_full_funding():
    row = record("oist", deadline="2027-04-15T23:59:00+09:00")
    attach("oist-support", [row], fixture("oist-support"))
    s = describe(row)
    assert "stipend" in s["flags"] and "full" not in s["flags"]
    assert not s["costs"] and any("JPY" in text for text in s["funding"])
    proof = next(f for f in s["facts"] if f["field"] == "stipend")
    assert proof["url"] == registry()["oist-support"][0] and proof["observed"] == NOW.isoformat()


@pytest.mark.parametrize("offset,expected", [(-1, False), (0, True), (35, True), (36, False)])
def test_scoped_filters_do_not_borrow_a_notice_clock(offset, expected):
    row = record("oist", deadline="2027-04-15T23:59:00+09:00")
    attach("oist-support", [row], fixture("oist-support"))
    when = NOW + timedelta(hours=offset)
    index = Index(generated=NOW.isoformat(), items=[row], attribution=[], sources={})
    query = Query(flags=["stipend"], sort="funding", layer="all")
    assert bool(index.query(query, now=when)["total"]) is expected
    query.keep_unknown = True
    assert index.query(query, now=when)["total"] == 1
    row.rules["funding"] = {"allow": ["funded"], "evidence": "Direct grant"}
    flags, _ = current_facets(row, describe(row), when)
    assert "funded" in flags and ("stipend" in flags) is expected
    nsf = record("simpler-grants", deadline="2027-03-02")
    attach("nsf-sstem", [nsf], fixture("nsf-sstem"))
    assert ("individual" in current_facets(nsf, describe(nsf), when)[1]) is expected


def test_isolated_replay_including_empty_and_mixed_dates():
    base = Path("docs")
    previous = Index.read()
    when = max(NOW, moment(previous.generated))
    data = json.loads((base / "api/v1/observations.json").read_bytes())
    for key in GUIDES:
        data[key] = dict(
            source=key,
            attempted=NOW.isoformat(),
            status=200,
            requests=2,
            complete=True,
            pages=[fixture(key)],
            run="123456",
            egress="direct",
        )
    index = derive(base, data, when, previous)
    assert not any(index.sources[key].get("error") for key in GUIDES)
    assert index == derive(base, data, when, index)
    data["nsf-sstem"]["pages"][0]["rows"][0]["facts"]["country"] = "untrusted"
    failed = derive(base, data, when, previous)
    assert failed.sources["nsf-sstem"]["error"] == "ValueError"
    assert not failed.sources["oist-support"].get("error")


def test_checkpoint_never_replaces_an_observation():
    attempts = prior_attempts(NOW)
    assert "nsf-sstem" in attempts
    assert not prior_attempts(NOW - timedelta(hours=1))
    config = json.loads(Path("sources/aperture.json").read_bytes())
    assert not (attempts.keys() & set(due(config, attempts, NOW)))
    assert set(attempts) <= set(due(config, attempts, NOW + timedelta(days=1)))


def test_concentration_groups_related_sources():
    sample = [record(s) for s in ["simpler-grants", "grants-gov", "board-a", "board-b"]]
    assert concentration(sample)["hhi"] == 0.375
    platforms = concentration(sample, platform=True)
    assert platforms["providers"] == 2 and platforms["top1"] == 0.5
    assert concentration([])["top1"] is None


def test_count_only_explicit_regions_once():
    assert regions("San Jose, CA") == {"unspecified"}
    assert regions("Austin, USA; Boston, United States | Canada") == {"US", "CA"}
