"""Differential tests use local data only, including a fixed adversarial rule set."""

import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from crawler.agent import TOOLS, invoke
from crawler.cognition import decide, describe, project
from crawler.eligibility import Rule, combine
from crawler.nexus import Index, Profile, Record, moment

VECTORS = json.loads(Path("benchmarks/ocb/v1/synthetic.json").read_bytes())
FIXTURE = Record(
    id="fixture",
    source="fixture",
    title="OCB fixture",
    kind="other",
    url="https://example.org/fixture",
    observed="2026-12-29T00:00:00Z",
    expires="2026-12-30T00:00:00Z",
    evidence={},
)


@pytest.fixture(scope="module")
def snapshot():
    return Index.read()


def vector(case):
    row = FIXTURE.model_copy(update={"conflicts": case.get("conflicts", [])})
    time = moment(case.get("at", "2026-12-29T13:00:00Z"))
    return row, case["semantic"], case["profile"], time


@pytest.mark.parametrize("case", VECTORS, ids=lambda x: x["id"])
def test_decision(case):
    assert decide(*vector(case))["overall"] == case["expect"]


def test_browser_differential(snapshot):
    node = shutil.which("node")
    assert node, "Install Node.js to compare the browser and Python engines"
    examples = [vector(c) for c in VECTORS]
    now = moment(snapshot.generated)
    for row in snapshot.items:
        semantic = describe(row)
        if semantic["required"] or semantic["preferences"]:
            examples.append((row, semantic, {"degree": "master", "enrollment": "enrolled"}, now))
    inputs = [[r.model_dump(), s, p, int(t.timestamp() * 1000)] for r, s, p, t in examples]
    code = """
        require('./crawler/static/cognition.js');
        const rows = JSON.parse(require('fs').readFileSync(0, 'utf8'));
        process.stdout.write(JSON.stringify(rows.map(r=>Cognition.evaluate(...r))));
    """
    actual = json.loads(
        subprocess.run(  # noqa: S603 - fixed local runner, data only on stdin
            [node, "-e", code],
            input=json.dumps(inputs).encode(),
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
    )
    for case, result in zip(examples, actual, strict=True):
        assert result == decide(*case)


def test_boolean_algebra_and_unknown():
    for pair in itertools.product(
        ["TRUE", "FALSE", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE"], repeat=2
    ):
        assert combine("any", pair) == combine("any", pair[::-1])
        assert combine("all", pair) == combine("all", pair[::-1])
        assert combine("not", [combine("not", [pair[0]])]) == pair[0]
        if "FALSE" in pair:
            assert combine("all", pair) == "FALSE"
        if "TRUE" not in pair:
            assert combine("any", pair) != "TRUE"


@pytest.mark.parametrize(
    "bad",
    [
        {"op": "all", "args": []},
        {"op": "in", "field": "not_a_profile_field", "values": ["x"]},
        {"op": "range", "field": "age", "min": 21, "max": 20},
        {"op": "range", "field": "age", "min": True},
        {"op": "range", "field": "degree", "min": 1},
        {"op": "range", "field": "project_end", "max": "2027-02-29"},
        {"op": "if", "args": [{"op": "unknown", "field": "degree"}]},
        {"op": "unknown", "field": "age", "expires": "2027-01-01"},
        {"op": "in", "field": "degree", "values": []},
        {"op": "unrestricted", "field": "degree", "args": []},
    ],
)
def test_bad_expression(bad):
    with pytest.raises(ValueError):
        Rule.model_validate(bad)


def test_projections_reference_real_fields(snapshot):
    extension = project(snapshot)
    assert extension["generated"] == snapshot.generated
    assert len(extension["items"]) == len(snapshot.items)
    for row in snapshot.items:
        semantic = extension["items"][row.id]
        for fact in semantic["facts"]:
            value = row.model_dump()
            for key in fact["locator"].split("."):
                value = value[int(key)] if isinstance(value, list) else value[key]
            assert value
        if row.expires:
            assert decide(row, semantic, {}, moment(row.expires))["overall"] in {
                "unknown",
                "conflict",
            }


def test_structured_comparison_and_receipts(snapshot):
    now = moment(snapshot.generated)
    assert {"eligibility", "search", "compare", "verify_source", "health"} <= TOOLS.keys()
    profile = {"degree": "master", "enrollment": "enrolled", "funding": "funded"}
    hits = invoke(
        snapshot,
        "search",
        {
            "layer": "all",
            "opportunity_type": "research_internship",
            "profile": profile,
            "decision": "review",
        },
        now=now,
    )["items"]
    assert hits
    uid = hits[0]["id"]
    other = next(r.id for r in snapshot.items if r.id != uid)
    compared = invoke(snapshot, "compare", {"profile": profile, "ids": [uid, other]}, now=now)
    result = invoke(snapshot, "eligibility", {"id": uid, "profile": profile}, now=now)
    assert compared["items"][0]["decision"] == hits[0]["decision"] == result["decision"]
    assert "sources" in invoke(snapshot, "health", {"source": hits[0]["source"]})
    with pytest.raises(ValueError):
        invoke(snapshot, "compare", {"ids": [uid, uid]})
    with pytest.raises(ValueError):
        invoke(snapshot, "health", {"source": "no_such_source"})
    with pytest.raises(ValueError):
        Profile(birth_date=1000000)


def test_topics_never_prove_admission_and_prize_is_not_a_fee():
    row = FIXTURE.model_copy(
        update={
            "title": "Ship Design and Marine Propulsion Competition",
            "evidence": {"requirements": {"prize_pool": "JPY 500000", "loan": "USD 2000"}},
        }
    )
    semantic = describe(row)
    assert set(semantic["disciplines"]) >= {"marine", "ocean"}
    assert semantic["costs"] == []
    assert not {"free", "full", "funded"}.intersection(semantic["flags"])
    assert "Total prize pool: JPY 500000" in semantic["funding"]
    assert (
        decide(row, semantic, {"discipline": "marine"}, moment(row.observed))["overall"]
        == "unknown"
    )


def test_stale_restriction_and_no_fee_are_separate(snapshot):
    row = FIXTURE.model_copy(
        update={
            "rules": {"fee": {"evidence": "no entry fee", "allow": ["free"], "exclusive": True}},
            "status": "unavailable",
        }
    )
    subset = snapshot.model_copy(update={"items": [row]})
    args = {"flags": ["free"], "layer": "all"}
    assert not invoke(subset, "search", args, now=moment(row.observed))["items"]
    assert invoke(subset, "search", args | {"keep_unknown": True}, now=moment(row.observed))[
        "items"
    ]
    match = invoke(subset, "eligibility", {"id": row.id, "profile": {"fee": "free"}})
    assert match["decision"]["overall"] == "unknown"
    assert match["dimensions"]["fee"]["state"] == "unknown"


def test_local_trace_does_not_echo_profile():
    answer = "private-location-example"
    row = FIXTURE.model_copy(
        update={
            "rules": {"location": {"evidence": "Paris", "allow": ["paris"]}},
        }
    )
    result = decide(row, describe(row), {"location": answer}, moment(row.observed))
    assert answer not in json.dumps(result)
    assert result["trace"][0]["provided"] and result["trace"][0]["input_field"] == "location"
