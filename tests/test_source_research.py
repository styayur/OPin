"""Non-production research does not infer eligibility or perform any network I/O."""

import json
import re
from datetime import datetime
from urllib.parse import urlsplit

import pytest

from tools import source_research as research


def test_specific_maritime_topics_are_not_sponsor_or_internship_matches():
    rows = [
        dict(id="a", title="Marine Robotics", field="海洋机器人", layer="radar"),
        dict(id="b", title="航运脱碳与轮机工程", layer="verified"),
        dict(id="c", title="Summer internship", organizer="Marine Engineering", layer="verified"),
        dict(id="d", title="Submarine engineering", layer="radar"),
        dict(id="e", title="Ship-design", program="ship design", layer="archive"),
    ]
    index = dict(generated="2027-01-01T12:00:00Z", items=rows)
    result = research.search(index)
    assert result["matches"] == 3 and result["denominator"] == 5
    assert result["layers"] == {"archive": 1, "radar": 1, "verified": 1}
    assert result["subjects"]["Marine Engineering"] == ["b"]
    assert result["subjects"]["Ship Design"] == ["e"]
    with pytest.raises(ValueError):
        research.search(index | {"items": [*rows, rows[0]]})


def test_grant_detail_requires_same_identity_and_no_untrusted_referral():
    row = dict(
        source="simpler-grants",
        url="https://simpler.grants.gov/opportunity/12345678-abcd-1234-9876-123456789012",
        id="example",
        program="123",
        title="Ocean fellowship",
        organizer="Sponsor",
        deadline="2027-01-31",
    )
    html = b"""
    <main><h1>Ocean fellowship</h1><p>Agency:<!-- --> Sponsor</p>
    <span data-testid="opportunity-header-status"><span>Open</span>
    <span>Open opportunity</span></span>
    <li><span>Funding opportunity number<!-- -->:</span>123</li>
    <li><span>Closing<!-- -->:</span><span>January 31, 2027</span></li>
    <div><p>Award min.</p><p>$0</p></div><div><p>Award max.</p><p>Not specified</p></div>
    <a href="https://www.grants.gov/search-results-detail/100">Apply on Grants.gov</a>
    <div data-testid="opportunity-description">
    <h2>Eligibility</h2><div>Miscellaneous</div>
    <h3>Additional information on eligibility</h3><div>Private contact details</div>
    </div></main>
    """
    result = research.grant_fields(row, html)
    assert result["award_min_usd"] == 0 and result["award_max_usd"] is None
    assert "Private" not in str(result)
    assert "submission_scope" not in result
    for body in (
        html.replace(b"Sponsor", b"Other"),
        html.replace(b"January", b"February"),
        html.replace(b"Ocean", b"Lab"),
        html.replace(b"Open", b"Closed"),
        html.replace(b"100", b"100?user=123"),
        html.replace(b"www.grants.gov", b"www.example.org"),
        html.replace(b"$0", b"$10K"),
        html + html,
    ):
        with pytest.raises(ValueError):
            research.grant_fields(row, body)


def test_matrix_binds_factual_summaries_to_research_responses():
    matrix = json.loads(research.MATRIX.read_bytes())
    requests = matrix["requests"]
    assert matrix["request_count"] == len(requests)
    hosts, forbidden = set(), set()
    receipts = {}
    for visit in requests:
        parsed = urlsplit(visit["url"])
        assert parsed.scheme == "https" and parsed.hostname
        assert not (parsed.username or parsed.password or parsed.query or parsed.fragment)
        assert parsed.hostname not in forbidden
        hosts.add(parsed.hostname)
        if visit["code"] == 200:
            assert re.fullmatch("[0-9a-f]{64}", visit["sha256"])
            receipts[visit["url"], visit["observed"]] = visit["sha256"]
        if visit["code"] in {401, 403, 429} or visit.get("retry_after"):
            forbidden.add(parsed.hostname)
        assert datetime.fromisoformat(visit["observed"]).tzinfo is not None
    assert matrix["host_count"] == len(hosts)
    assert len({x["id"] for x in matrix["grant_reviews"]}) == 13
    for fact in matrix["grant_reviews"]:
        assert fact["response_sha256"] == receipts[fact["url"], fact["observed"]]
        assert re.fullmatch("[0-9a-f]{64}", fact["eligibility_sha256"])
        assert fact["limits_zh"]
    assert set(matrix["maritime_search"]["subjects"]) == set(research.SUBJECTS)
    fresh = b'{"generated":"2027-01-01T12:00:00Z","items":[]}'
    updated = research.review(fresh, matrix)
    assert not updated["baseline"] and updated["private_responses_replayed"] == 0
    assert updated["grant_id_overlap"] == []
