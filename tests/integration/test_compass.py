import json
from pathlib import Path

from crawler.models.opportunity import Opportunity
from crawler.site import match_rule


def test_only_bound_rules_can_support_a_personal_assessment():
    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    items = [Opportunity.model_validate(row) for row in data["items"]]
    rules = {item.id: result for item in items if (result := match_rule(item))}
    assert len(rules) == 7 and all(k.startswith("cern-") for k in rules)
    item = next(o for o in items if o.id in rules)
    assert rules[item.id]["expires"] and rules[item.id]["until"]
    for key, value in (
        ("content_hash", "b" * 64),
        ("canonical_url", "https://careers.cern/jobs/other/"),
        ("health", "unavailable"),
    ):
        changed = item.model_copy(deep=True)
        setattr(changed.source, key, value)
        assert match_rule(changed) is None
    item.eligibility.note = "Everyone welcome"
    assert match_rule(item) is None
