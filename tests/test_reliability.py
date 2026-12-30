"""Isolated, synthetic feed responses. Public data is only ever read for replay tests."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from crawler.health import feed_delay, legacy_attempts
from crawler.nexus import Index, classify, moment
from crawler.security.client import FetchResult
from tools import intake, pages
from tools.nexus import consolidate, derive, from_row, import_feed, valid_posting

NOW = datetime(2026, 12, 29, 16, tzinfo=UTC)
SITE = Path("docs")


def capture(monkeypatch, key, responses):
    class Transport:
        def __init__(self, policy, **kwargs):
            self.options = kwargs
            self.stats = SimpleNamespace(requests=1)
            self.policy = policy
            self.enforce_robots = False

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def egress_mode(self):
            return "direct"

        def get(self, url):
            assert self.enforce_robots and self.options["max_redirects"] == 0
            assert self.options["max_bytes"] <= 8_000_000
            assert self.stats.requests < self.options["max_requests"]
            self.stats.requests += 1
            response = responses.pop(0)
            if isinstance(response, str):
                return FetchResult(url, error=response)
            media, body = response
            return FetchResult(
                url,
                status=200,
                headers={"content-type": media},
                body=body,
                content_hash=hashlib.sha256(body).hexdigest(),
            )

    monkeypatch.setattr(intake, "RestrictedClient", Transport)
    result = intake.collect(key, intake.registry()[key])
    assert not responses
    return result | {"run": "123"}


def encoded(data):
    return "application/json", json.dumps(data).encode()


@pytest.mark.parametrize("error", ["timeout", "oversize", "blocked_policy", "access_denied"])
def test_network_faults_are_isolated(monkeypatch, error):
    result = capture(monkeypatch, "board-oceanx", [error])
    assert result["error"] == error and not result["complete"]
    assert result["requests"] == 2 and not result["pages"]


def test_layout_mime_xml_and_encoding_fail_closed(monkeypatch):
    html = ("text/html", b"<html><h1>Changed layout</h1></html>")
    assert capture(monkeypatch, "grants-rss", [html])["error"] == "invalid_media_type"
    assert capture(monkeypatch, "ukri", [html])["error"] == "invalid_layout"
    assert capture(monkeypatch, "ukri", [("text/html", b"\xff")])["error"] == "UnicodeDecodeError"
    rss = b'<!DOCTYPE rss [<!ENTITY msg "message">]><rss><item>&msg;</item></rss>'
    with pytest.raises(ValueError):
        intake.project("grants-rss", rss)
    key = "board-oceanx"
    broken = encoded({"jobs": [], "meta": {"total": 50}})
    assert capture(monkeypatch, key, [broken])["error"] == "ValueError"


def test_structurally_valid_zero_is_distinct_from_an_unknown_empty(monkeypatch):
    key = "board-oceanx"
    jobs = [
        {"id": 5, "title": "Intern", "internal_job_id": None},
        {"id": 6, "title": "Senior Scientist"},
    ]
    receipt = capture(monkeypatch, key, [encoded({"jobs": jobs, "meta": {"total": 2}})])
    assert receipt["complete"] and receipt["pages"][0]["scanned"] == 2
    assert import_feed(key, receipt, datetime.now(UTC)) == ([], 0)
    receipt["pages"][0].pop("scanned")
    with pytest.raises(ValueError):
        import_feed(key, receipt, datetime.now(UTC))
    damaged = encoded({"jobs": [{"id": 5, "caption": "Intern"}], "meta": {"total": 1}})
    assert capture(monkeypatch, key, [damaged])["error"] == "invalid_layout"


def test_per_row_failure_preserves_valid_posts_and_rejects_secrets(monkeypatch):
    key = "board-oceanx"
    jobs = [
        {"id": 12, "title": "Marine Intern", "absolute_url": "https://other.example/12"},
        {"id": 13, "title": None},
        {
            "id": 14,
            "title": "Science Intern",
            "absolute_url": "https://job-boards.greenhouse.io/oceanx/jobs/14",
            "details": "private full description",
        },
    ]
    receipt = capture(monkeypatch, key, [encoded({"jobs": jobs, "meta": {"total": 3}})])
    assert "private" not in json.dumps(receipt)
    (item,), rejected = import_feed(key, receipt, datetime.now(UTC))
    assert rejected == 2 and item.title == "Science Intern"
    assert classify(item, datetime.now(UTC)) == "radar"


def test_paginate_raw_posts_not_filtered_matches(monkeypatch):
    key = "lever-kepler"
    full = encoded([{"text": "Engineer", "id": n + 1} for n in range(intake.PAGE_SIZE)])
    uid = "a" * 36
    single = encoded(
        [
            {
                "id": uid,
                "text": "Mechanical Intern",
                "hostedUrl": "https://jobs.lever.co/kepler/" + uid,
            }
        ]
    )
    receipt = capture(monkeypatch, key, [full, single])
    assert receipt["complete"] and receipt["requests"] == 3
    assert f"skip={intake.PAGE_SIZE}&" in receipt["pages"][1]["url"]
    (item,), rejected = import_feed(key, receipt, datetime.now(UTC))
    assert not rejected and item.title == "Mechanical Intern"
    receipt["pages"][0]["scanned"] = 1
    with pytest.raises(ValueError):
        import_feed(key, receipt, datetime.now(UTC))
    assert capture(monkeypatch, key, [full, full])["error"] == "repeated_page"


def test_backoff_has_a_floor_ceiling_and_a_success_reset():
    config = {"interval_hours": 24}
    assert feed_delay(config, {"error": "empty"}) == timedelta(days=2)
    for n, days in [(1, 4), (2, 8), (3, 16), (22, 16)]:
        assert feed_delay(config, {"error": "timeout", "failures": n}) == timedelta(days=days)
    assert feed_delay(config, {"failures": 12}) == timedelta(days=1)


def test_an_access_stop_blocks_other_boards_on_the_host_across_runs():
    cfg = pages.read(Path("sources/aperture.json"))
    prior = {
        "lever-kepler": {"error": "blocked_policy", "attempted": NOW.isoformat()},
    }
    first = set(intake.due(cfg, prior, NOW + timedelta(hours=95)))
    after = set(intake.due(cfg, prior, NOW + timedelta(hours=96)))
    assert "board-oceanx" in first
    assert not any(k.startswith("lever-") for k in first)
    assert "lever-tri" in after and "lever-kepler" not in after


def test_eu_job_url_stays_bound_to_employer_and_identifier():
    posting = "https://job-boards.eu.greenhouse.io/imc/jobs/5036172101"
    assert valid_posting("board-imc", "5036172101", posting)
    assert not valid_posting("board-isam", "5036172101", posting)
    assert not valid_posting("board-imc", "503617210", posting)
    assert not valid_posting("board-imc", "5036172101", posting + "?token=example")


def test_programme_fact_scope_and_fee_are_independent_of_funding():
    deadline = "Fall 2027 Internship April 15, 2027, 23:59 (JST UTC+9)"
    page = {
        "url": intake.registry()["oist"][0],
        "observed": NOW.isoformat(),
        "sha256": "2" * 64,
        "rows": [],
    }
    doc = (
        f"<p>{deadline}</p><p>Current or graduated PhD students are not eligible.</p>"
        "<p>The application fee for the Research Internship Program is 5,000 JPY.</p>"
    )
    page["rows"] = intake.project("oist", doc.encode())
    item = from_row("oist", page["rows"][0], page, NOW)
    assert item.evidence["requirements"]["application_fee"] == "5000 JPY"
    assert item.rules["fee"]["allow"] == ["paid"] and "funding" not in item.rules
    assert "phd" in item.rules["degree"]["deny"]
    assert item.deadline == "2027-04-15T23:59:00+09:00"
    page["rows"] = [{"line": deadline}]
    original = from_row("oist", page["rows"][0], page, NOW)
    assert not original.rules and "requirements" not in original.evidence


def test_replay_partial_does_not_delete_and_outage_does_not_renew():
    previous = Index.read()
    instant = moment(previous.generated)
    feeds = pages.read(SITE / "api/v1/observations.json")
    source = "simpler-grants"
    original = next(r for r in previous.items if r.source == source and r.layer == "verified")
    data = feeds[source]
    selected = next(p for p in data["pages"] if original.evidence["fields"] in p["rows"])
    selected["rows"].remove(original.evidence["fields"])
    data["complete"] = False
    data["attempted"] = (instant + timedelta(seconds=1)).isoformat()
    if "audit" in data:
        # Model a newly collected bounded page, with the receipt for that projection.
        from tools.ledger import feed_audit

        data["audit"] = feed_audit(source, data, data["audit"]["policy"])
    partial = derive(SITE, feeds, instant + timedelta(seconds=2), previous)
    held = next(r for r in partial.items if r.id == original.id)
    assert held.expires == original.expires and held.observed == original.observed
    assert held.status == "unavailable" and held.layer == "radar"
    state = partial.sources[source]["health"]
    assert state["state"] == "PARTIAL" and not state["deletion_candidates"]
    data["error"] = "timeout"
    data["attempted"] = (instant + timedelta(seconds=3)).isoformat()
    stamp = instant + timedelta(seconds=4)
    outage = derive(SITE, feeds, stamp, partial)
    assert outage == derive(SITE, feeds, stamp, outage)
    h = outage.sources[source]["health"]
    assert h["state"] == "DEGRADED" and h["failures"] == 1 and not h["valid"]
    assert h["last_success"] == state["last_success"]
    assert "volume_drop" in h["alerts"] and not h["deletion_candidates"]


def test_different_posts_and_annual_editions_are_not_merged():
    first = next(r for r in Index.read().items if r.source.startswith("board-"))
    other = first.model_copy(update={"id": "post2", "url": first.url + "2"})
    assert len(consolidate([first, other])) == 2
    grant = next(r for r in Index.read().items if r.source == "simpler-grants")
    earlier = grant.model_copy(update={"id": "previous", "edition": "2024"})
    assert len(consolidate([grant, earlier])) == 2


def test_health_counters_are_redacted_and_do_not_authorize_a_rollback(tmp_path):
    report = {
        "expected_sources": ["cie"],
        "missing_details": [],
        "missing_active": [],
        "finished": NOW.isoformat(),
        "sources": [
            {
                "source_id": "cie",
                "fetch_error": "fetch_error:http_error:404",
                "requests": 3,
                "error": True,
                "rejected": 1,
                "discovered": 1,
                "quarantined": 0,
                "redirects": [],
                "parser_failures": {},
                "sensitive": "private-content",
                "rolled_back": True,
                "egress_mode": "direct",
            }
        ],
    }
    (tmp_path / "collection.json").write_text(json.dumps(report))
    checkpoint = {"attempts": {"cie": NOW.isoformat()}, "validators": ["private-etag"]}
    (tmp_path / "cadence.json").write_text(json.dumps(checkpoint))
    digest = "sha256:" + "e" * 64
    result = legacy_attempts({}, tmp_path, 32, digest, False)
    assert result["cie"]["error"] == "fetch_error:http_error:404"
    assert "private" not in str(result)
    with pytest.raises(ValueError):
        legacy_attempts({}, tmp_path, 32, "mismatch", False)


def test_only_latest_feed_attempt_per_source_survives_preview(monkeypatch, tmp_path):
    def run(uid, branch, event="workflow_dispatch"):
        return {
            "id": uid,
            "head_branch": branch,
            "head_repository": {"full_name": pages.REPO},
            "path": pages.WORKFLOW,
            "event": event,
            "run_attempt": 1,
            "display_title": "Verify refresh candidate",
        }

    runs = [
        run(34, "untrusted"),
        run(33, "cognition/integration", "schedule"),
        run(32, "cognition/integration"),
        run(31, "main", "schedule"),
    ]
    main = {"ukri": {"attempted": NOW.isoformat()}}
    preview = {
        "ukri": {"attempted": (NOW - timedelta(days=1)).isoformat()},
        "board-oceanx": {"attempted": NOW.isoformat()},
    }

    def api(command, path):
        assert command == "api"
        if "runs?" in path:
            return {"workflow_runs": runs}
        return {"jobs": [{"name": "aperture", "conclusion": "success"}]}

    def unpack(artifact, paths):
        assert artifact in (31, 32)
        data = preview if artifact == 32 else main
        paths["aperture.json"].write_text(json.dumps(data))

    monkeypatch.setattr(pages, "gh", api)
    monkeypatch.setattr(pages, "artifacts", lambda n: {"aperture-cadence": n})
    monkeypatch.setattr(pages, "unpack", unpack)
    pages.recover_feed_attempts(tmp_path)
    assert pages.read(tmp_path / "aperture.json") == preview | main
