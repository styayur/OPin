import json
from pathlib import Path

import pytest

from crawler.contract import DatasetV1, dataset_schema, quality_report


def snapshot():
    return json.loads(Path("docs/data/opportunities.json").read_bytes())


def test_contract_and_quality_can_be_reproduced_without_network():
    payload = snapshot()
    assert dataset_schema() == json.loads(Path("docs/data/dataset-v1-schema.json").read_bytes())
    report = quality_report(payload)
    assert report == json.loads(Path("docs/data/quality.json").read_bytes())
    assert (
        sum(report["by_source"].values())
        == sum(report["by_basis"].values())
        == len(payload["items"])
    )
    assert report["blind_accuracy"] is report["false_open_rate"] is None


@pytest.mark.parametrize(
    "defect", ["quality", "extra", "status", "count", "verification", "identity", "version"]
)
def test_inconsistent_dataset_is_rejected(defect):
    data = snapshot()
    first = data["items"][0]["id"]
    if defect == "quality":
        del data["quality"][first]
    elif defect == "extra":
        data["quality"]["missing"] = data["quality"][first]
    elif defect == "status":
        data["quality"][first]["availability"]["verified_open"] = True
    elif defect == "count":
        data["counts"]["verified_open"] += 1
    elif defect == "verification":
        data["quality"][first]["last_verified"] = data["generated_at"]
    elif defect == "identity":
        data["items"].append(data["items"][0])
    else:
        data["schema_version"] = 2
    with pytest.raises(ValueError):
        DatasetV1.model_validate(data)


def test_parsing_alone_does_not_set_a_public_verification_time(tmp_path):
    from crawler.site import build
    from tests.unit.test_publish import _seed

    with _seed(tmp_path) as db:
        site = tmp_path / "site"
        build(db, site)
        (item,) = json.loads((site / "data/opportunities.json").read_bytes())["items"]
        assert item["source"]["last_verified_at"] is None
        assert item["verification"]["reviewed_at"] is None
        assert db.get_opportunity(item["id"]).verification.reviewed_at
