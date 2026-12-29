import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler.agent import invoke, serve
from crawler.nexus import Index, Profile, Query, classify, evaluate, moment
from crawler.security.client import RestrictedClient
from crawler.security.network import BlockedTarget, GuardPolicy
from tools.intake import project
from tools.nexus import consolidate, import_feed, uk_date, verify


@pytest.fixture(scope="module")
def index():
    return Index.read()


def test_full_projection(index):
    verify(Path("docs"))
    assert len({i.id for i in index.items}) == len(index.items)
    assert all(i.id and i.source in index.sources for i in index.items)
    assert all(i.layer != "verified" for i in index.items if i.source == "ccfddl")


def test_date_semantics(index):
    now = moment(index.generated)
    r = next(r for r in index.items if r.source == "ukri" and r.deadline and r.layer == "verified")
    assert classify(r, now) == "verified"
    assert classify(r, moment(r.expires)) != "verified"
    assert classify(r, moment(r.deadline)) == "archive"
    unavailable = r.model_copy(update={"status": "unavailable"})
    assert classify(unavailable, now) == "radar"
    assert classify(unavailable, moment(r.deadline)) == "archive"
    assert classify(r, moment(r.observed) - timedelta(seconds=1)) != "verified"
    assert classify(r.model_copy(update={"conflicts": ["status"]}), now) == "radar"
    assert classify(r.model_copy(update={"evidence": {}}), now) == "radar"
    assert (
        classify(r.model_copy(update={"opens": (now + timedelta(minutes=1)).isoformat()}), now)
        == "radar"
    )
    assert classify(r.model_copy(update={"deadline": now.date().isoformat()}), now) == "radar"
    assert uk_date("8 July 2027 4:00pm UK time") == "2027-07-08T16:00:00+01:00"
    assert uk_date("8 January 2027 4:00pm UK time") == "2027-01-08T16:00:00+00:00"
    with pytest.raises(ValueError):
        uk_date("7/8/27")


def test_cross_source_conflict_keeps_both(index):
    r = next(r for r in index.items if r.source == "ukri" and r.layer == "verified" and r.deadline)
    alternate = r.model_copy(
        update={
            "id": "low-priority",
            "source": "unknown",
            "deadline": "2029-09-01",
            "official": False,
        }
    )
    (item,) = consolidate([alternate, r.model_copy(deep=True)])
    assert item.source == "ukri"
    assert item.conflicts == ["deadline"] and item.alternatives[0]["id"] == alternate.id
    assert classify(item, moment(index.generated)) == "radar"


def test_query_and_mcp(index):
    snapshot = moment(index.generated)
    rows = index.query(Query(q="资助", limit=2), now=snapshot)
    assert rows["total"] > 2 and rows["next_offset"] == 2
    page = index.query(Query(q="资助", offset=2, limit=1), now=snapshot)
    assert page["items"][0]["id"] not in {i["id"] for i in rows["items"]}
    assert index.query(Query(since=snapshot, layer="all"), now=snapshot)["total"] == 0
    assert index.query(Query(q="实习", layer="all"), now=snapshot)["total"] > 0
    assert all(r["deadline"] for r in invoke(index, "deadlines", {})["items"])
    uid = page["items"][0]["id"]
    messages = [
        ("initialize", {}),
        ("notifications/initialized", {}),
        ("tools/list", {}),
        *(
            ("tools/call", {"name": tool, "arguments": args})
            for tool, args in [
                ("search", {"limit": 1}),
                ("verify_source", {"id": uid}),
                ("deadlines", {"limit": 1}),
                ("eligibility", {"id": uid, "profile": {"age": 19}}),
                ("write", {}),
                ("search", {"index": "secret/path"}),
            ]
        ),
    ]
    stream = "".join(
        json.dumps(dict(jsonrpc="2.0", method=m, params=p, **({} if i == 1 else {"id": i}))) + "\n"
        for i, (m, p) in enumerate(messages)
    )
    output = io.StringIO()
    serve(index, io.StringIO(stream), output)
    replies = [json.loads(line)["result"] for line in output.getvalue().splitlines()]
    assert len(replies) == 8
    assert all(t["annotations"]["readOnlyHint"] for t in replies[1]["tools"])
    assert not any(r["isError"] for r in replies[2:6])
    assert all(r["isError"] for r in replies[6:])
    assert "secret/path" not in output.getvalue()


@pytest.mark.parametrize(
    "query",
    [
        {"limit": 101},
        {"offset": -1},
        {"since": "2026-01-01"},
        {"profile": {"age": True}},
        {"local_path": "arbitrary"},
    ],
)
def test_untrusted_query(query):
    with pytest.raises(ValueError):
        Query.model_validate(query)


def test_match_states(index):
    now = moment(index.generated)
    record = next(r for r in index.items if r.layer == "verified").model_copy(
        update={
            "rules": {
                "age": {"min": 18, "max": 29, "evidence": "18–29"},
                "nationality": {"deny": ["cn"], "evidence": "sample exclusion"},
                "degree": {"allow": ["master"], "evidence": "see course"},
            }
        }
    )
    p = Profile(age=18, nationality="CN", degree="bachelor")
    match = evaluate(record, p, now)
    assert match["result"] == "mismatch"
    assert {v["state"] for v in match["dimensions"].values()} == {
        "match",
        "mismatch",
        "review",
        "unknown",
    }
    assert evaluate(record, p, moment(record.expires))["result"] == "unknown"
    assert evaluate(record, Profile(age=17), now)["result"] == "mismatch"


def test_projected_links_bind_source_and_posting():
    from tools.nexus import valid_posting

    assert valid_posting("board-test", "123", "https://job-boards.greenhouse.io/test/jobs/123")
    assert not valid_posting("board-test", "123", "https://stripe.com/jobs/search?gh_jid=123")
    assert not valid_posting("board-test", "123", "https://job-boards.greenhouse.io/test/jobs/1234")
    assert (
        project(
            "ukri",
            b'<h3><a href="https://wwwXukri.org/opportunity/call/">Test</a></h3><dl><dt>Funders</dt><dd>A</dd></dl>',
        )
        == []
    )


def test_unregistered_post_is_refused():
    with RestrictedClient(GuardPolicy()) as client:
        client.enforce_robots = True
        with pytest.raises(BlockedTarget):
            client.search("https://example.org/post", payload={})
        assert client.stats.requests == 0


def test_robots_and_receipt_are_mandatory():
    receipt = json.loads(Path("docs/api/v1/observations.json").read_bytes())["ukri"]
    for defect in [
        {"requests": 0},
        {"egress": "tunnel"},
        {"source": "other"},
        {"error": "blocked"},
    ]:
        with pytest.raises(ValueError):
            import_feed("ukri", receipt | defect, datetime.now(UTC))
    assert "token" not in str(
        project("grants-gov", b'{"errorcode":0,"token":"secret","data":{"oppHits":[{"id":"100"}]}}')
    )


def test_public_grant_bound_to_row_and_opportunity_number():
    from tools.nexus import from_row

    path = "/opportunity/99999999-1111-2222-3333-444444444444"
    sample = f'''<table><thead><tr><th>Close date</th><th>Status</th><th>Title</th>
        <th>Agency</th></tr></thead><tbody><tr>
        <td><div class="flex-2">Jan 6, 2027</div></td>
        <td>Open<div class="flex-2">Forecasted</div></td>
        <td><div class="flex-2"><a href="{path}">Grant</a> Number: EX-A</div></td>
        <td><div class="flex-2">Fund <span>Posted date</span>: Dec 8, 2026</div></td>
        </tr></tbody></table>'''
    key = "simpler-grants"
    (raw,) = project(key, sample.encode())
    assert raw["agency"] == "Fund" and raw["number"] == "EX-A"
    now = datetime(2026, 12, 27, tzinfo=UTC)
    page = {
        "observed": now.isoformat(),
        "url": "https://simpler.grants.gov/search",
        "sha256": "a" * 64,
    }
    assert classify(from_row(key, raw, page, now), now) == "radar"
    event = from_row(key, raw | {"status": "Open"}, page, now)
    assert classify(event, now) == "verified"
    assert classify(event, datetime(2027, 1, 6, tzinfo=UTC)) != "verified"
    assert project(key, sample.replace(path, "https://example.org" + path).encode()) == []
    with pytest.raises(ValueError):
        from_row(key, raw | {"path": "//other" + path}, page, now)
    restricted = from_row(
        key, raw | {"status": "Open", "title": "Limited competition grant"}, page, now
    )
    assert evaluate(restricted, Profile(), now)["result"] == "review"
    other = event.model_copy(update={"source": "grants-gov", "id": "other"})
    assert len(consolidate([event, other])) == 1


def test_programme_catalogue_does_not_prove_a_scholarship():
    from tools.nexus import from_row

    url = "https://erasmus-plus.ec.europa.eu/projects/search/details/123456789"
    html = (
        '<article><a href="https://university.example">Joint MSc</a>'
        f'<div><a href="{url}">{url}</a></div></article>'
    )
    (raw,) = project("erasmus-mundus", html.encode())
    assert raw == dict(title="Joint MSc", url=url)
    now = datetime(2026, 12, 27, tzinfo=UTC)
    page = {
        "observed": now.isoformat(),
        "url": "https://www.eacea.ec.europa.eu/",
        "sha256": "a" * 64,
    }
    event = from_row("erasmus-mundus", raw, page, now)
    assert classify(event, now) == "radar" and "funding" not in event.rules
    assert project("erasmus-mundus", html.replace("europa.eu", "europaXeu").encode()) == []


def test_failed_feed_does_not_refresh_evidence_or_cause_replay_drift(index):
    from tools.nexus import derive

    feeds = json.loads(Path("docs/api/v1/observations.json").read_bytes())
    failed = "simpler-grants"
    feeds[failed]["error"] = "timeout"
    at = moment(index.generated)
    original = next(i for i in index.items if i.source == failed and i.layer == "verified")
    rebuilt = derive(Path("docs"), feeds, at, index)
    held = next(i for i in rebuilt.items if i.id == original.id)
    assert held.status == "unavailable" and held.observed == original.observed
    assert held.layer == "radar" and held.evidence == original.evidence
    assert any(i.layer == "verified" and i.source != "simpler-grants" for i in rebuilt.items)
    assert derive(Path("docs"), feeds, at, rebuilt) == rebuilt


def test_duration_requires_consistent_clocks_and_uninterrupted_probes():
    from tools.soak import assess

    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        dict(
            utc=(start + timedelta(seconds=i * 600)).isoformat(),
            sequence=i,
            elapsed=i * 600,
            hashes={},
            commit="test",
        )
        for i in range(433)
    ]
    assert assess(rows[:-1])["status"] == "RUNNING"
    assert assess(rows)["status"] == "DURATION_MET"
    rows[70]["elapsed"] += 125
    assert assess(rows)["status"] == "INTERRUPTED"
    rows[70]["elapsed"] -= 125
    rows[70]["hashes"]["index"] = "changed"
    assert assess(rows)["status"] == "INTERRUPTED"


def test_bilingual_intern_query_uses_word_boundaries(index):
    from crawler.nexus import matches

    row = index.items[0].model_copy(
        update=dict(
            source="example",
            kind="conference",
            organizer="",
            location="",
            field="",
            program="",
            series="",
            edition="",
            title="International Conference on Internal Medicine",
        )
    )
    for q in ("intern", "实习", "internships"):
        assert not matches(row, q)
        for title in ["UK intern, policy", "2027 Interns", "Science Internship", "Research Co-op"]:
            assert matches(row.model_copy(update={"title": title}), q)


def test_public_projection_excludes_withheld_prose(index):
    assert index.license == "NOASSERTION"
    data = json.loads(Path("docs/data/opportunities.json").read_bytes())
    assert data["license"] == "NOASSERTION"
    for row in index.items:
        if index.sources[row.source].get("origin") != "horizon":
            continue
        fields = row.evidence["fields"]
        assert not set(fields).intersection({"summary", "copyright_terms"})
        assert all("excerpt" not in fields.get(k, {}) for k in ("entry_fee", "prize", "categories"))
        if "fee" in row.rules:
            assert row.rules["fee"]["evidence"] in {
                "entry_fee.status = paid",
                "entry_fee.status = free",
            }
