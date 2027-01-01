"""The CLI is non-interactive and every path reports a code.

These tests keep the promises that matter for automation: nothing reaches the
network unless a live check was asked for, an unsafe registry is a distinct
failure, and only registered hosts can be probed.
"""

from __future__ import annotations

import json

import pytest

import crawler.cli as cli
from crawler.models.source import Registry

SPEC = {
    "id": "a-example",
    "name": "A Example Notices",
    "homepage": "https://a.example.org/",
    "enabled": True,
    "source_type": "university_announcement",
    "allowed_hosts": ["a.example.org"],
    "entry_urls": ["https://a.example.org/news/list.html"],
    "detail_path_prefixes": ["/news/"],
    "adapter": "html_list",
    "policy_review": {
        "status": "approved",
        "reviewed_at": "2026-12-01",
        "reviewer": "styayur",
        "robots_url": "https://a.example.org/robots.txt",
        "robots_allows": True,
    },
    "added_on": "2026-12-01",
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A checkout-shaped directory: registry, egress and database all local."""
    registry = tmp_path / "registry.json"
    registry.write_text(
        json.dumps({"schema_version": 1, "sources": [SPEC]}, ensure_ascii=False), encoding="utf-8"
    )
    (tmp_path / "egress.json").write_text(json.dumps({"tunnel_ranges": []}), encoding="utf-8")
    policy_dir = tmp_path / "policies"
    monkeypatch.setattr(cli, "REGISTRY_PATH", registry)
    monkeypatch.setattr(cli, "DB_PATH", tmp_path / "index.sqlite3")
    from crawler import sources as sources_module

    monkeypatch.setattr(sources_module, "POLICY_DIR", policy_dir)
    return tmp_path


@pytest.fixture
def no_sockets(monkeypatch):
    """Any attempt to build a real client fails the test instead of the network."""

    class _ExplainsItself:
        def __init__(self, *_a, **_k):
            raise AssertionError("the CLI opened a network client when it should not have")

    monkeypatch.setattr(cli, "RestrictedClient", _ExplainsItself)


def payload_of(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


def test_status_reports_registry_and_egress(workspace, no_sockets, capsys):
    assert cli.main(["status", "--json"]) == cli.EXIT_OK
    data = payload_of(capsys)
    assert data["registry"] == {
        "total": 1,
        "enabled": 1,
        "by_review": {"approved": 1},
        "by_adapter": {"html_list": 1},
    }
    # Whatever the host's egress file declares is what status must surface, verbatim.
    from crawler.config import load_egress

    assert data["egress"]["tunnel_ranges"] == load_egress()["tunnel_ranges"]
    assert data["database"]["error"] == "no database yet; run 'opindex init'"


def test_init_creates_a_readable_database(workspace, capsys):
    assert cli.main(["init"]) == cli.EXIT_OK
    capsys.readouterr()
    assert cli.main(["status", "--json"]) == cli.EXIT_OK
    assert payload_of(capsys)["database"]["records"] == 0


def test_sources_list_is_machine_readable(workspace, capsys):
    assert cli.main(["sources", "list", "--json"]) == cli.EXIT_OK
    rows = payload_of(capsys)["sources"]
    assert rows[0]["id"] == "a-example"
    assert rows[0]["hosts"] == "a.example.org"


def test_offline_check_declares_reachability_unverified(workspace, capsys):
    assert cli.main(["sources", "check", "--offline"]) == cli.EXIT_OK
    out = capsys.readouterr().out
    assert "REVIEW" in out
    assert "reachability is unverified" in out


def test_policy_note_help_matches_written_format(no_sockets, capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["sources", "check", "--help"])
    assert exit_info.value.code == 0
    assert "sources/policies/<id>.json" in capsys.readouterr().out


def test_offline_check_can_write_a_review_note(workspace, no_sockets, capsys):
    assert cli.main(["sources", "check", "--offline", "--notes"]) == cli.EXIT_OK
    note = workspace / "policies" / "a-example.json"
    assert note.exists()
    recorded = json.loads(note.read_text(encoding="utf-8"))
    assert recorded["verdict"] == "REVIEW"
    assert recorded["robots_allowed"] is None


def test_unknown_source_is_a_usage_error(workspace, no_sockets, capsys):
    assert cli.main(["sources", "check", "--offline", "--source", "nope"]) == cli.EXIT_USAGE
    assert "no source matched" in capsys.readouterr().err


def test_a_registry_that_breaks_the_gate_is_unsafe_configuration(workspace, capsys):
    broken = json.loads(workspace.joinpath("registry.json").read_text(encoding="utf-8"))
    broken["sources"][0]["policy_review"]["status"] = "pending"
    workspace.joinpath("registry.json").write_text(json.dumps(broken), encoding="utf-8")
    assert cli.main(["status", "--json"]) == cli.EXIT_OK  # status reports, it does not crash
    assert "RegistryError" in payload_of(capsys)["registry"]["error"]
    assert cli.main(["sources", "list"]) == cli.EXIT_UNSAFE_CONFIG


def test_validate_reports_a_clean_registry_and_no_records(workspace, capsys):
    assert cli.main(["validate", "--registry-only", "--json"]) == cli.EXIT_OK
    assert payload_of(capsys) == {
        "registry_sources": 1,
        "records_checked": 0,
        "invalid": 0,
        "problems": [],
        "ok": True,
    }


def test_validate_fails_on_a_stored_record_that_no_longer_parses(workspace, capsys):
    from crawler.storage.db import Database

    assert cli.main(["init"]) == cli.EXIT_OK
    capsys.readouterr()
    db = Database(workspace / "index.sqlite3")
    try:
        from crawler.models.opportunity import Opportunity
        from tests.conftest import make_opportunity

        opp = Opportunity.model_validate(make_opportunity())
        db.upsert_opportunity(opp, publishable=True, source_id="a-example")
        # A record that drifted from the schema: stored text that no longer parses.
        db._conn.execute(
            "UPDATE opportunities SET canonical_json = '{oops' WHERE id = ?", (opp.id,)
        )
        db._conn.commit()
    finally:
        db.close()
    assert cli.main(["validate", "--json"]) == cli.EXIT_FAILURE
    report = payload_of(capsys)
    assert report["invalid"] == 1
    assert report["problems"][0].startswith("mlh-2026-spring-hackathon:")


def test_probe_refuses_a_host_that_is_not_registered(workspace, capsys):
    assert cli.main(["net", "probe", "--source", "elsewhere"]) == cli.EXIT_USAGE
    assert "only registered hosts" in capsys.readouterr().err


def test_probe_reports_a_blocked_resolution(workspace, monkeypatch, capsys):
    from crawler.security import network

    def _refuse(*_a, **_k):
        raise network.BlockedTarget("resolver answered with a loopback address")

    monkeypatch.setattr(network, "filter_addresses", _refuse)
    assert cli.main(["net", "probe", "--source", "a-example", "--json"]) == cli.EXIT_UNAVAILABLE
    data = payload_of(capsys)
    assert "loopback" in data["hosts"]["a.example.org"]["error"]


def test_an_overbroad_tunnel_range_is_not_silently_accepted(workspace, monkeypatch, capsys):
    """A bad egress file must stop the run rather than quietly widen the hole."""

    def _refuse(*_a, **_k):
        raise cli.BlockedTarget("tunnel range 10.0.0.0/8 would re-permit private space")

    monkeypatch.setattr(cli, "load_egress", _refuse)
    assert cli.main(["sources", "check"]) == cli.EXIT_UNAVAILABLE
    assert "blocked by egress policy" in capsys.readouterr().err


def test_main_translates_an_unsafe_guard_into_exit_code_3(workspace, monkeypatch, capsys):
    from crawler.security.client import UnsafeConfigurationError

    def _boom(*_a, **_k):
        raise UnsafeConfigurationError("the transport internals moved")

    monkeypatch.setattr(cli, "command_status", _boom)
    assert cli.main(["status"]) == cli.EXIT_UNSAFE_CONFIG
    assert "unsafe configuration" in capsys.readouterr().err


def test_registry_is_the_only_source_of_hosts(workspace):
    registry = cli.load_registry(workspace / "registry.json")
    assert isinstance(registry, Registry)
    assert [s.id for s in registry.enabled_sources()] == ["a-example"]
