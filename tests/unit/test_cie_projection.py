import json
from pathlib import Path

import pytest

from crawler.models.opportunity import Opportunity
from crawler.publish import portal_record


@pytest.mark.parametrize("uid", ["cie-f35833a718634b53", "cie-b54ffff576d5d866"])
def test_editorial_eligibility_is_stable_and_reopens_on_change(uid):
    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    row = Opportunity.model_validate(next(x for x in data["items"] if x["id"] == uid))
    assert row.eligibility.note.startswith("资格摘要")
    assert portal_record(row).eligibility == row.eligibility
    proof = row.verification.field_evidence["eligibility"]
    assert len(proof.excerpt) < 16
    proof.excerpt += "changed"
    with pytest.raises(ValueError, match="CIE criteria changed"):
        portal_record(row)
