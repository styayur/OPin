"""Regress the benchmark itself, including failure and abstention accounting."""

from hashlib import sha256
from zipfile import ZipFile

import pytest

from crawler.nexus import Record
from tools.ocb import Scores, evidence, extraction, performance, ratio, run, synthetic
from tools.ocb_cases import Case, british, checked, conferences, labels, legacy, us_date
from tools.ocb_reference import REVISION, source_files


def test_frozen_labels_are_complete_and_unique():
    data = list(conferences())
    assert len(data) == len({case.key for case in data}) == 992
    assert len({case.fields["field"] for case in data}) == 10
    assert any(len(case.rounds) > 1 for case in data)
    assert any(case.rounds == ("TBD",) and case.fields["deadline"] == "" for case in data)
    assert len(list(legacy())) == 31
    decisions = labels("decisions.json")
    assert len({key for d in decisions for key in d["targets"]}) == 12
    assert sum(len(d["profiles"]) * len(d["targets"]) for d in decisions) == 48


def test_frozen_synthetic_cases_run_offline():
    report = performance(synthetic())
    assert report["cases"] == report["distinct_targets"] == 48
    assert report["errors"] == []
    assert report["conflict_recognized"] == ratio(2, 2)
    assert report["unsafe_admission"]["n"] == 0
    assert report["false_admission"]["d"] > 0
    assert report["false_exclusion"]["d"] > 0
    assert extraction() == {"accuracy": ratio(14, 14), "errors": []}


def test_gate_rejects_input_drift_before_scoring(tmp_path):
    api = tmp_path / "api/v1"
    api.mkdir(parents=True)
    (api / "observations.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match=r"digest for observations\.json"):
        run(tmp_path)


def test_pinned_csv_on_windows(tmp_path):
    source = tmp_path / "holdout.csv"
    source.write_bytes(b"row\r\n")
    assert checked(source, sha256(b"row\n").hexdigest()) == "row\n"
    with pytest.raises(ValueError, match="digest"):
        checked(source, sha256(b"Row\n").hexdigest())


def test_archive_commit_comment_alone_cannot_authorize_changed_sources(tmp_path):
    path = tmp_path / "tree.zip"
    with ZipFile(path, "w") as source:
        source.comment = REVISION.encode()
        source.writestr("test/conference/AI/aaai.yml", "other: data")
    with pytest.raises(ValueError, match="content mismatch"):
        source_files(path)


def test_false_admission_is_not_diluted_by_unresolved_profiles():
    report = performance(
        [("case", "s", "ineligible", "met", False)]
        + [("other", "s", "unknown", "unknown", False)] * 99
    )
    assert report["accuracy"] == ratio(99, 100)
    assert report["false_admission"] == ratio(1, 1)
    assert report["unsafe_admission"] == ratio(1, 100)
    assert report["false_exclusion"]["value"] is None
    assert report["unsupported"] == ["case"]


def test_abstention_is_not_a_correct_decision():
    report = performance(
        [("one", "x", "met", "unknown", False), ("two", "x", "ineligible", "partial", False)]
    )
    assert report["determinate_on_known"] == ratio(0, 2)
    assert report["accuracy"] == ratio(0, 2)
    assert report["recall"] == ratio(0, 1)
    assert report["precision"]["value"] is None


def test_wrong_missing_and_overclaimed_fields_count_separately():
    scores = Scores()
    case = Case(
        "one",
        "source",
        "kind",
        "review",
        dict(a="expected", b="missing", c="", d="expected", e=False),
    )
    for key, value in {"a": "wrong", "b": None, "c": "extra", "d": "expected", "e": False}.items():
        scores.field(case, key, value)
    results = scores.report()
    for key in ("all", "source/source", "language/en", "kind/kind", "review/review"):
        assert results[key]["accuracy"] == ratio(2, 5)
        assert results[key]["precision"] == results[key]["recall"] == ratio(1, 3)
        assert results[key]["f1"] == ratio(2, 6)
    assert results["field/b"]["recall"] == ratio(0, 1)
    assert results["field/e"]["precision"] == ratio(0, 0)
    assert [m["field"] for m in scores.misses] == ["a", "b", "c"]


def test_source_rows_do_not_share_evidence():
    case = Case("project", "source", "kind", "review", {})
    page = {
        "url": "https://example.org/catalog",
        "sha256": "a" * 64,
        "observed": "2026-12-29T12:00Z",
    }
    cell = {"title": "Project A"}
    row = Record(
        id="fixture",
        title="Project A",
        source="source",
        kind="kind",
        url="https://example.org/project-a",
        observed=page["observed"],
        evidence={**page, "fields": cell},
    )
    assert evidence(case, row, {"project": (page, cell)})
    assert not evidence(case, row, {"project": (page, {"title": "Project B"})})
    assert not evidence(case, row, {"project": ({**page, "sha256": "b" * 64}, cell)})
    assert not evidence(case, None, {})


def test_reference_date_precision_and_season():
    assert british("8 July 2027 4:00pm UK time") == "2027-07-08T16:00:00+01:00"
    assert british("8 January 2027 12:00am UK time") == "2027-01-08T00:00:00+00:00"
    assert british("8 July 2027") == us_date("Jul 8, 2027") == "2027-07-08"
    assert british("Open - no closing date") == ""
    with pytest.raises(ValueError):
        us_date("Feb 29, 2027")
