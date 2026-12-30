"""Exercise the independent benchmark and its safeguards, without network requests."""

import json
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from tools.ocb2_bundle import archive
from tools.ocb2_census import census, match_clause
from tools.ocb2_inputs import (
    PINS,
    ROOT,
    read,
    validate_calls,
    validate_groups,
    verified_bytes,
)
from tools.ocb2_stats import exact, ratio, score
from tools.ocb_v2 import AT, audit, describe, projected_rows, run, scholarship_review


def test_first_run_stays_bound_to_public_labels():
    first = json.loads((ROOT / "first-run.json").read_bytes())
    assert first["inputs"] == PINS
    assert first["decisions"]["all"]["accuracy"]["n"] == 1434
    assert first["decisions"]["errors"][0]["id"] == "utokyo-utrip-2027"
    assert first["official_projection"]["errors"][0]["record"] == "ukri-a2cedba29f5e8c93"


def test_attested_inputs_and_private_evidence_are_immutable(tmp_path):
    name = "answers.json"
    private = tmp_path / name
    private.write_bytes((ROOT / name).read_bytes().replace(b"\n", b"\r\n"))
    assert read(name, tmp_path) == read(name)
    private.write_bytes(b"[]")
    with pytest.raises(ValueError, match="input digest"):
        read(name, tmp_path)
    with pytest.raises(ValueError, match="receipt digest"):
        verified_bytes(private, PINS[name])


def test_group_integrity_guards_holdout_and_pairs():
    rows = read("vacancies.csv")
    profiles = read("profiles.csv")
    pairs = read("pairs.csv")
    validate_groups(rows, profiles, pairs)
    with pytest.raises(ValueError, match="Repeated"):
        validate_groups(rows + rows[:1], profiles, pairs)
    with pytest.raises(ValueError, match="overlap"):
        validate_groups(rows, profiles, pairs + rows[:1])
    with pytest.raises(ValueError, match="split leakage"):
        validate_groups(rows, [*profiles, {**profiles[0], "split": "other"}], pairs)
    future = next(r for r in profiles if r["split"] == "time_out")
    shifted = [{**r, "updated": "20260101"} if r["hire"] == future["hire"] else r for r in rows]
    with pytest.raises(ValueError, match="Date split"):
        validate_groups(shifted, profiles, pairs)
    calls = read("calls.json")
    with pytest.raises(ValueError, match="source split"):
        validate_calls([*calls, {**calls[0], "split": "development"}])


def test_exact_binomial_and_cluster_denominators():
    assert exact(0, 10) == pytest.approx((0, 0.3084971078))
    assert exact(10, 10) == pytest.approx((0.6915028922, 1))
    assert exact(1, 2) == pytest.approx((0.012579117, 0.987420883))
    assert ratio([])["value"] is None
    with pytest.raises(ValueError):
        ratio([("bogus", 2, 1)])
    repeated = ratio([("one notice", 0, 1)] * 500)
    assert repeated["clusters"] == 1 and repeated["ci95"] is None
    assert repeated["cluster_event_ci95"] == pytest.approx((0, 0.975))
    mixed = [("a", 2, 3), ("b", 0, 1), ("a", 1, 1)]
    assert ratio(mixed)["method"] == "cluster_bootstrap"
    assert ratio(mixed) == ratio(mixed[::-1])


def paired_rows(expected, actual):
    return [
        dict(id=i, cluster=i, expected=a, actual=b, linked=True)
        for i, (a, b) in enumerate(zip(expected, actual, strict=True))
    ]


def test_missing_and_wrong_values_do_not_receive_credit():
    fields = paired_rows([0, "A", "B", None, None], [0, "C", None, "D", None])
    report = score(fields)
    assert report["accuracy"]["value"] == 2 / 5
    assert report["precision"]["value"] == 1 / 3
    assert report["recall"]["value"] == 1 / 3
    assert report["f1"]["value"] == 1 / 3


def test_unknown_everywhere_cannot_pass_decisions():
    gold = ["met", "ineligible", "partial", "unknown", "conflict"]
    abstain = score(paired_rows(gold, ["unknown"] * 5), True)
    assert abstain["false_admission"]["n"] == 0
    assert abstain["recall"]["value"] == 0
    assert abstain["precision"]["value"] is None
    assert abstain["determinate_on_known"]["value"] == 0
    assert abstain["conflict_recognized"]["value"] == 0
    permissive = score(paired_rows(gold, ["met"] * 5), True)
    assert permissive["unsafe_admission"]["n"] == 4
    assert permissive["unknown_admission"]["n"] == 2


def test_official_probes_keep_missing_cases():
    result = audit([], AT)
    assert result["necessary_recall"]["d"] == 19
    assert result["necessary_recall"]["n"] == 0
    assert len(result["errors"]) == 20
    assert result["actionable"]["recall"]["value"] == 0


def test_census_respects_query_instants_and_actual_publication_evidence():
    rows = list(projected_rows(read("projection.json")))
    index = dict(generated=AT.isoformat(), items=[r.model_dump() for r in rows])
    semantic = dict(generated=AT.isoformat(), items={r.id: describe(r) for r in rows})
    result = census(index, semantic)
    assert 0 < result["actionable"] <= result["verified"] < result["total"]
    entry = next(r for r in index["items"] if r["source"] == "kaust-vsrp")
    key = entry["id"]
    assert key in result["actionable_ids"]
    entry["evidence"]["eligibility"] = ""
    assert key not in census(index, semantic)["actionable_ids"]
    entry["expires"] = index["generated"]
    assert key not in census(index, semantic)["verified_ids"]
    with pytest.raises(ValueError, match="snapshot"):
        census(index, {**semantic, "generated": "2026-12-31T00:00:00Z"})
    with pytest.raises(ValueError, match="snapshot"):
        census({**index, "items": index["items"] + [entry]}, semantic)


def test_irrelevant_expired_or_reversed_terms_do_not_create_actionability():
    good = dict(op="in", field="institution_country", evidence="UK organisation", values=["gb"])
    missing = dict(op="unknown", field="institution_type", evidence="Other requirements")

    def valid(rule):
        return match_clause(rule, {"institution_country"}, AT, "ukri")

    assert valid(good)
    assert not valid({**good, "expires": AT.isoformat()})
    assert not valid({**good, "values": ["US"]})
    assert not valid({**good, "evidence": ""})
    assert not valid({**good, "conflict": True})
    assert not valid(dict(op="not", args=[good]))
    assert not valid(dict(op="if", args=[good, missing]))


def test_supplement_has_its_own_clock_and_rejects_degree_substitution():
    assert len(read("sydney.json")) == 2
    assert scholarship_review([], AT)["status"] == "NOT_APPLICABLE"
    target = dict(op="in", field="target_degree", evidence="PhD", values=["phd"])
    assert match_clause(target, {"target_degree"}, AT, "sydney-engineering")
    for invalid in ({"field": "degree"}, {"values": ["bachelor"]}):
        assert not match_clause({**target, **invalid}, {"target_degree"}, AT, "sydney-engineering")


def test_fixed_sources_and_regressions():
    report = run()
    assert report["status"] == "PASS"
    assert report["population"]["qualification_notices"] == 480
    assert report["population"]["negative_XML_employers"] == 449
    assert report["population"]["human_signatures"] == 0
    assert report["XML_template_sensitivity"]["false_admission"]["clusters"] == 35
    assert report["synthetic"] == {"cases": 17, "errors": []}
    assert report["private_replay"] == {
        "xml": "NOT_RUN",
        "programmes": "NOT_RUN",
        "scholarships": "NOT_RUN",
    }
    assert report["deduplication"]["pairs"] == 55
    assert report["later_scholarships"]["actionable"]["accuracy"]["n"] == 2
    assert report["later_scholarships"]["rejected_probes"]["d"] == 7
    assert report["official_projection"]["necessary_recall"]["d"] == 19
    operational = report["official_projection"]["operational_fields"]
    assert operational["groups"]["all"]["accuracy"]["d"] == 14
    overall = report["decisions"]["groups"]["all"]
    assert overall["accuracy"]["d"] == 1435
    assert overall["false_admission"]["d"] == 473
    assert overall["conflict_recognized"]["d"] == 11
    assert overall["unknown_retained"]["d"] == 483
    assert not report["decisions"]["errors"]


def test_bundle_deterministic_and_private_paths_excluded():
    payload = archive({"public/file": b"record"})
    assert payload == archive({"public/file": b"record"})
    with ZipFile(BytesIO(payload)) as z:
        assert z.read("SHA256SUMS").decode() == sha256(b"record").hexdigest() + "  public/file\n"
    for entry in (
        {"../outside": b""},
        {"file": b"/" + b"home/user"},
        {"file": b"name" + b"@example.org"},
    ):
        with pytest.raises(ValueError):
            archive(entry)


def test_summary_does_not_log_the_evidence_report(monkeypatch, capsys):
    from tools import ocb_v2

    monkeypatch.setattr("sys.argv", ["tools.ocb_v2", "--gate"])
    monkeypatch.setattr(ocb_v2, "run", lambda *_: {"status": "PASS", "notes": "local-only"})
    ocb_v2.main()
    assert capsys.readouterr().out == "OCB v2 passed\n"
