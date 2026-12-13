"""robots.txt reading, source probing and the registry's approval gate."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from crawler.models.source import PolicyReview, Registry, SourceSpec
from crawler.security.client import FetchError
from crawler.sources import approval_stub, check_source, parse_robots, robots_decision

ROBOTS = """User-agent: *
Disallow: /private/
Allow: /private/public.html
Crawl-delay: 2

User-agent: opportunity-index
Disallow: /admin/
Sitemap: https://a.example.org/sitemap.xml
"""


def test_groups_and_rules_parse() -> None:
    groups = parse_robots(ROBOTS)
    assert [g.agents for g in groups] == [["*"], ["opportunity-index"]]
    # An advisory Crawl-delay and a Sitemap line must not become path rules.
    assert [r.path for r in groups[0].rules] == ["/private/", "/private/public.html"]
    assert [r.path for r in groups[1].rules] == ["/admin/"]


def test_unknown_lines_are_ignored_not_fatal() -> None:
    groups = parse_robots("User-agent: *\nHostkey: nope\nDisallow: /x\n")
    assert groups[0].rules[0].path == "/x"


@pytest.mark.parametrize(
    ("path", "agent", "allowed"),
    [
        ("/public/page.html", "*", True),
        ("/private/secret.html", "*", False),
        ("/private/public.html", "*", True),
        ("/admin/users", "*", True),
        ("/admin/users", "opportunity-index", False),
    ],
)
def test_longest_match_and_agent_group_decide(path: str, agent: str, allowed: bool) -> None:
    verdict, note = robots_decision(ROBOTS, path, agent)
    assert verdict is allowed
    assert note


def test_missing_robots_is_not_a_refusal() -> None:
    assert robots_decision("", "/anything", "opportunity-index") == (
        True,
        "no applicable group",
    )


def test_wildcard_only_disallow_all_everything() -> None:
    assert robots_decision("User-agent: *\nDisallow: /\n", "/x", "bot")[0] is False


def test_empty_disallow_means_open() -> None:
    assert robots_decision("User-agent: *\nDisallow:\n", "/x", "bot")[0] is True


class _StubResult:
    def __init__(self, status=200, body=b"", error=None, detail="", media="text/html") -> None:
        self.status = status
        self.body = body or None
        self.error = error
        self.detail = detail
        self.not_modified = False
        self.media_type = media

    def text(self) -> str:
        return (self.body or b"").decode("utf-8")


class _StubClient:
    """Answers robots.txt and one entry URL without any socket."""

    def __init__(self, robots: _StubResult, entry: _StubResult) -> None:
        self.robots = robots
        self.entry = entry
        self.closed = False
        self.urls: list[str] = []

    def get(self, url: str, **_kw):
        self.urls.append(url)
        return self.robots if url.endswith("/robots.txt") else self.entry

    def close(self) -> None:
        self.closed = True


def spec(**overrides) -> SourceSpec:
    payload = {
        "id": "a-example",
        "name": "A Example Notices",
        "homepage": "https://a.example.org/",
        "enabled": True,
        "source_type": "university_announcement",
        "expected_grade": "A",
        "allowed_hosts": ["a.example.org"],
        "entry_urls": ["https://a.example.org/news/list.html"],
        "detail_path_prefixes": ["/news/"],
        "adapter": "html_list",
        "policy_review": {
            "status": "approved",
            "reviewed_at": "2026-12-01",
            "robots_url": "https://a.example.org/robots.txt",
            "robots_allows": True,
            "reviewer": "styayur",
            "notes": "server-rendered list, public notices",
        },
        "added_on": date(2026, 12, 1),
    }
    payload.update(overrides)
    return SourceSpec.model_validate(payload)


def test_check_source_reports_ok_for_a_polite_open_source() -> None:
    client = _StubClient(
        _StubResult(body=b"User-agent: *\nDisallow: /private/\n"),
        _StubResult(status=200, body=b"<html>list</html>"),
    )
    report = check_source(spec(), client=client, live=True, user_agent="opportunity-index")
    assert report.verdict == "OK"
    assert report.robots_allowed is True
    assert report.review_patch["robots_allows"] is True
    assert client.closed is False  # the caller owns a borrowed client


def test_check_source_flags_a_disallowed_entry() -> None:
    client = _StubClient(
        _StubResult(body=b"User-agent: *\nDisallow: /news/\n"),
        _StubResult(status=200, body=b"<html>list</html>"),
    )
    report = check_source(spec(), client=client, live=True, user_agent="opportunity-index")
    assert report.verdict == "DISALLOWED"


def test_check_source_stops_on_a_forbidden_robots() -> None:
    client = _StubClient(_StubResult(status=403, error=FetchError.ACCESS_DENIED), _StubResult())
    report = check_source(spec(), client=client, live=True)
    assert report.verdict == "BLOCKED"
    # A hard stop must not go on to hammer the entry URLs.
    assert all(url.endswith("/robots.txt") for url in client.urls)


def test_check_source_records_unreachable() -> None:
    client = _StubClient(
        _StubResult(status=404, body=b""),
        _StubResult(status=0, error=FetchError.CONNECT, detail="connection refused"),
    )
    assert check_source(spec(), client=client, live=True).verdict == "UNREACHABLE"


def test_configuration_only_check_touches_nothing() -> None:
    class _Never:
        def get(self, *_a, **_k):
            raise AssertionError("live=False must not fetch")

        def close(self) -> None:
            return None

    report = check_source(spec(), client=_Never(), live=False)
    assert report.verdict == "REVIEW"
    assert "no network" in " ".join(report.findings)


def test_an_ip_literal_host_never_enters_the_registry() -> None:
    with pytest.raises(ValidationError):
        spec(allowed_hosts=["127.0.0.1"])
    with pytest.raises(ValidationError):
        spec(allowed_hosts=["a.example.org:8443"])


def test_enabled_requires_an_approved_review() -> None:
    with pytest.raises(ValidationError, match="cannot be enabled"):
        spec(enabled=True, policy_review={"status": "pending"})


def test_approved_review_needs_a_robots_decision() -> None:
    with pytest.raises(ValidationError, match=r"robots\.txt decision"):
        spec(
            policy_review={
                "status": "approved",
                "reviewed_at": "2026-12-01",
                "reviewer": "styayur",
            }
        )


def test_entry_urls_must_belong_to_an_allowed_host() -> None:
    with pytest.raises(ValidationError):
        spec(entry_urls=["https://elsewhere.example.org/list.html"])


def test_registry_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        Registry(sources=[spec(), spec()])


def test_registry_lookup_and_enabled_filter() -> None:
    off = spec(id="b-example", name="B Example", enabled=False, policy_review=PolicyReview())
    registry = Registry(sources=[spec(), off])
    assert registry.get("a-example") is not None
    assert registry.get("missing") is None
    assert [s.id for s in registry.enabled_sources()] == ["a-example"]


def test_approval_stub_records_facts_but_never_self_approves() -> None:
    client = _StubClient(
        _StubResult(body=b"User-agent: *\nDisallow: /private/\n"),
        _StubResult(status=200, body=b"<html>x</html>"),
    )
    report = check_source(spec(), client=client, live=True, user_agent="opportunity-index")
    stub = approval_stub(report)
    assert stub["status"] == "pending"
    assert stub["reviewed_at"] is None
    assert stub["reviewer"] is None
    # The observed facts are carried forward so a human only has to confirm them.
    assert stub["robots_allows"] is True
    assert stub["robots_url"] == "https://a.example.org/robots.txt"


def test_entry_urls_are_readable_under_the_derived_path_set() -> None:
    """Detail prefixes alone would block the list page they came from."""
    from crawler.sources import source_path_prefixes

    listing = spec(
        entry_urls=["https://a.example.org/403982/403988/index.html"],
        detail_path_prefixes=["/n1/"],
    )
    assert source_path_prefixes(listing) == ("/403982/403988/", "/n1/")
    exact = spec(
        entry_urls=["https://a.example.org/news/list.html"], detail_path_prefixes=["/articles/"]
    )
    assert source_path_prefixes(exact) == ("/articles/", "/news/")
    page = spec(entry_urls=["https://a.example.org/competitions"], detail_path_prefixes=["/x/"])
    assert source_path_prefixes(page) == ("/competitions", "/x/")


def test_absent_robots_is_confirmed_allowed_not_left_unknown() -> None:
    client = _StubClient(
        _StubResult(status=404, body=b""), _StubResult(status=200, body=b"<html>list</html>")
    )
    report = check_source(spec(), client=client, live=True)
    assert report.robots_allowed is True
    assert report.verdict == "OK"
    assert "absence is not a refusal" in report.robots_note


def test_a_failed_robots_lookup_stays_unknown() -> None:
    client = _StubClient(
        _StubResult(status=0, error=FetchError.CONNECT),
        _StubResult(status=200, body=b"<html>x</html>"),
    )
    report = check_source(spec(), client=client, live=True)
    assert report.robots_allowed is None
    assert report.verdict == "REVIEW"
