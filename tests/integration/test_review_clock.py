"""Dated field reviews stay binding when a source-local coarse deadline passes."""

import json
from pathlib import Path

import pytest

from tools.score import expected, regressions, score


@pytest.mark.parametrize(
    "field,precision,period",
    [
        ("submission_deadline", "month", "2026-12"),
        ("registration_deadline", "year", "2026"),
    ],
)
def test_end_of_full_period_in_source_timezone(field, precision, period):
    row = {"id": "notice", "timezone": "Asia/Shanghai", "date_precision": {field: precision}}
    data = {"coarse_dates": {"notice": {field: period}}, "generated_at": "2026-12-31T15:59:59Z"}
    assert expected("unknown", row, data) == "unknown"
    data["generated_at"] = "2026-12-31T16:00:00Z"
    assert expected("unknown", row, data) == "closed"
    for status in ("archived", "cancelled", "closed"):
        assert expected(status, row, data) == status
    assert expected("unknown", row | {"timezone": "UTC"}, data) == "unknown"
    assert expected("unknown", row, data | {"coarse_dates": {}}) == "unknown"
    data["coarse_dates"]["notice"][field] = "2026-13"
    with pytest.raises(ValueError):
        expected("unknown", row, data)


def test_reviewed_month_cannot_be_open_or_expire_early():
    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    key = "chinawriter-fd015bcbf4ebe6f9"
    row = next(r for r in data["items"] if r["id"] == key)
    assert data["coarse_dates"][key] == {"submission_deadline": "2026-12"}
    assert row["submission_deadline"] is None
    for at, label in [
        ("2026-12-31T15:59:59Z", "unknown"),
        ("2026-12-31T16:00:00Z", "closed"),
    ]:
        data["generated_at"] = at
        for actual in ("unknown", "closed", "open"):
            row["status"] = actual
            error = actual != label
            assert ((key, "status") in score(data)[2]) == error
            assert (key + " review change in status" in regressions(data)) == error
        row["status"] = label
    data["coarse_dates"][key]["submission_deadline"] = "2026-11"
    assert (key, "deadline") in score(data)[2]
