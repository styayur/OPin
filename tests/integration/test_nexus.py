import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from crawler.agent import invoke, serve
from crawler.nexus import Index, Profile, Query, classify, evaluate, moment
from crawler.pipeline import RunReport, SourceOutcome
from crawler.security.client import RestrictedClient
from crawler.security.network import BlockedTarget, GuardPolicy
from crawler.sources import load_registry
from tools.intake import project
from tools.nexus import consolidate, import_feed, uk_date, verify
from tools.refresh import successful_partition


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


def test_programme_parsing_crosses_second_boundary(monkeypatch, tmp_path):
    from crawler import pipeline
    from crawler.storage.db import Database
    from tests.integration.test_release import PROGRAMMES
    from tests.security.test_client import make_client
    from tools.refresh import observed_in_run

    spec = next(x for x in load_registry().enabled_sources() if x.id == "gsoc")
    monkeypatch.setattr(pipeline, "EVIDENCE_DIR", tmp_path / "pages")
    begin = datetime(2026, 12, 27, 10, tzinfo=UTC)
    ticks = iter(begin + timedelta(seconds=i) for i in range(100))
    monkeypatch.setattr(pipeline, "_now", lambda: next(ticks))
    db = Database(tmp_path / "opportunities.db")
    client = make_client(
        [(200, {"content-type": "text/html"}, PROGRAMMES["gsoc"].encode())],
        hosts=set(spec.allowed_hosts),
        paths=tuple(),
    )
    try:
        report = pipeline.run([spec], db, client=client)
        (row,) = db.iter_opportunities(publishable_only=True)
        assert observed_in_run(row, None, report, spec)
        assert row.source.last_seen_at == moment(
            db.document_state(spec.entry_urls[0])["fetched_at"]
        )
    finally:
        client.close()
        db.close()


def test_isolation_cannot_hide_failed_writes():
    policies = {
        s.id: s for s in load_registry().enabled_sources() if s.id in {"cie", "chinawriter"}
    }
    broken = SourceOutcome("cie", requests=2, rolled_back=True, error="404")
    ok = SourceOutcome("chinawriter", requests=3, discovered=1, unchanged=1, egress_mode="direct")
    report = RunReport(1, "live", datetime.now(UTC).isoformat(), outcomes=[broken, ok])
    part, failed = successful_partition(report, policies, {}, {})
    assert failed == {"cie"} and part.outcomes == [ok] and report.outcomes == [broken, ok]
    broken.inserted = 1
    with pytest.raises(ValueError, match="Rollback"):
        successful_partition(report, policies, {}, {})
