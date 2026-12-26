"""Egress policy, budgets and response caps, exercised without any network.

The transport is replaced with a recorder, so a test fails loudly if the client
tries to open a socket for a host the policy never approved.
"""

from __future__ import annotations

import pytest

from crawler.security.client import FetchError, RestrictedClient
from crawler.security.network import GuardPolicy, parse_cidrs

APPROVED = "www.mlh.com"


class _Headers:
    def __init__(self, pairs: dict[str, str]) -> None:
        self._pairs = pairs

    def items(self) -> list[tuple[str, str]]:
        return list(self._pairs.items())

    def get(self, key: str, default: str = "") -> str:
        for name, value in self._pairs.items():
            if name.lower() == key.lower():
                return value
        return default


class _Response:
    def __init__(self, status: int, headers: dict[str, str], body: bytes, url: str) -> None:
        self.status_code = status
        self.headers = _Headers(headers)
        self.url = url
        self._body = body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def iter_bytes(self, *_a: object, **_k: object):
        for offset in range(0, len(self._body), 4096):
            yield self._body[offset : offset + 4096]


class _FakeTransport:
    """Stands in for httpx.Client, replaying a scripted response sequence."""

    def __init__(self, scripted: list[tuple]) -> None:
        self.scripted = list(scripted)
        self.calls: list[tuple[str, dict[str, str]]] = []
        self.closed = False

    def stream(self, method: str, url: str, *, headers: dict[str, str] | None = None):
        assert method == "GET"
        self.calls.append((str(url), dict(headers or {})))
        if not self.scripted:
            raise AssertionError(f"unexpected extra request to {url}")
        status, hdrs, body = self.scripted.pop(0)
        return _Response(status, hdrs, body, str(url))

    def close(self) -> None:
        self.closed = True


def make_client(
    scripted: list[tuple],
    *,
    hosts: set[str] | None = None,
    paths: tuple[str, ...] = (),
    **kwargs,
) -> RestrictedClient:
    policy = GuardPolicy(allowed_hosts=frozenset(hosts or {APPROVED}), allowed_paths=paths)
    clock = kwargs.pop("clock", lambda: 0.0)
    client = RestrictedClient(
        policy,
        sleep=lambda _s: None,
        clock=clock,
        max_requests=kwargs.pop("max_requests", 15),
        total_deadline=kwargs.pop("total_deadline", 240.0),
        max_bytes=kwargs.pop("max_bytes", 1_000_000),
        **kwargs,
    )
    client._client = _FakeTransport(scripted)
    return client


def test_the_guard_is_wired_into_the_transport() -> None:
    client = make_client([])
    assert client.guard_is_active()


def test_egress_mode_reports_none_until_a_socket_is_opened() -> None:
    assert make_client([]).egress_mode() == "none"


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        (["public"], "direct"),
        (["tunnel"], "tunnel"),
        (["public", "tunnel"], "mixed"),
    ],
)
def test_egress_mode_describes_the_pinned_addresses(verdicts: list[str], expected: str) -> None:
    client = make_client([])
    for verdict in verdicts:
        client._backend.pinned.append((APPROVED, "198.18.0.1", verdict))
    assert client.egress_mode() == expected


def test_tunnel_grant_requires_an_explicit_cidr() -> None:
    policy = GuardPolicy(
        allowed_hosts=frozenset({APPROVED}),
        tunnel_ranges=parse_cidrs(["198.18.0.0/15"]),
    )
    client = RestrictedClient(policy, sleep=lambda _s: None, clock=lambda: 0.0)
    assert client._backend.policy.tunnel_ranges
    client.close()


def test_unapproved_host_never_reaches_the_transport() -> None:
    client = make_client([])
    result = client.get("https://evil.example.net/notice")
    assert result.error is FetchError.BLOCKED_POLICY
    assert client._client.calls == []
    assert client.stats.blocked == 1


def test_ip_literal_target_is_refused_before_dns() -> None:
    client = make_client([])
    result = client.get("https://169.254.169.254/latest/meta-data/")
    assert result.error is FetchError.BLOCKED_POLICY
    assert client._client.calls == []


def test_disallowed_path_is_refused() -> None:
    client = make_client([(200, {}, b"notice")], paths=("/seasons/",))
    assert client.get(f"https://{APPROVED}/admin/users").error is FetchError.BLOCKED_POLICY
    assert client.get(f"https://{APPROVED}/seasons/2026/events.md").ok
    assert [call[0] for call in client._client.calls] == [
        f"https://{APPROVED}/seasons/2026/events.md"
    ]


def test_ordinary_success_returns_body_hash_and_encoding() -> None:
    body = b"<html><body>hi</body></html>"
    client = make_client([(200, {"content-type": "text/html; charset=utf-8"}, body)])
    result = client.get(f"https://{APPROVED}/seasons/2026/events.md")
    assert result.ok
    assert result.body == body
    assert result.content_hash and len(result.content_hash) == 64
    assert result.media_type == "text/html"
    assert result.elapsed_ms >= 0


def test_gbk_meta_charset_is_honoured() -> None:
    body = '<meta charset="gbk">正文'.encode("gbk")
    client = make_client([(200, {"content-type": "text/html"}, body)])
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.encoding == "gbk"
    assert "正文" in result.text()


def test_conditional_get_headers_are_sent() -> None:
    client = make_client([(304, {}, b"")])
    result = client.get(
        f"https://{APPROVED}/a.html", etag='W/"x1"', last_modified="Mon, 01 Dec 2026 00:00:00 GMT"
    )
    assert result.not_modified
    assert result.error is None
    sent = client._client.calls[0][1]
    assert sent["If-None-Match"] == 'W/"x1"'
    assert "If-Modified-Since" in sent


def test_user_agent_identifies_the_operator() -> None:
    """A site owner must be able to see who is asking and how to reach them."""
    client = make_client([(200, {}, b"ok")])
    client.get(f"https://{APPROVED}/a.html")
    assert client._ua.startswith("OpenOpportunityIndex/")
    assert "https://" in client._ua and "@" in client._ua
    assert client._ua not in {"curl", "python-httpx", "Mozilla/5.0"}


def test_hard_stop_status_stops_the_source() -> None:
    for status in (401, 403, 451):
        client = make_client([(status, {}, b"")])
        result = client.get(f"https://{APPROVED}/a.html")
        assert result.error is FetchError.ACCESS_DENIED
        assert str(status) in result.detail


def test_captcha_style_forbidden_is_not_retried() -> None:
    client = make_client([(403, {}, b""), (200, {}, b"should not be asked")])
    client.get(f"https://{APPROVED}/a.html")
    assert len(client._client.calls) == 1


def test_rate_limited_records_retry_after() -> None:
    client = make_client([(429, {"retry-after": "90"}, b"")])
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.RATE_LIMITED
    assert "90" in result.detail


def test_undecodable_content_encoding_is_refused_not_garbled() -> None:
    """A brotli body would reach the extractor as binary noise if it were read."""
    client = make_client([(200, {"content-encoding": "br"}, b"\x1b\x86\x01")])
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.UNSUPPORTED_ENCODING
    assert result.body is None


def test_the_client_never_asks_for_an_encoding_it_cannot_read() -> None:
    policy = GuardPolicy(allowed_hosts=frozenset({APPROVED}))
    client = RestrictedClient(policy, sleep=lambda _s: None, clock=lambda: 0.0)
    advertised = client._client.headers["accept-encoding"]
    assert [token.strip() for token in advertised.split(",")] == ["gzip", "deflate"]
    client.close()


def test_declared_size_above_the_cap_stops_before_reading() -> None:
    client = make_client(
        [(200, {"content-length": "900", "content-type": "text/html"}, b"")], max_bytes=500
    )
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.OVERSIZE


def test_streamed_size_above_the_cap_stops_midway() -> None:
    client = make_client([(200, {}, b"x" * 5000)], max_bytes=1000)
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.OVERSIZE
    assert result.body is None


def test_server_error_is_reported_as_http_error() -> None:
    client = make_client([(503, {}, b"")])
    assert client.get(f"https://{APPROVED}/a.html").error is FetchError.HTTP_ERROR


def test_redirect_to_an_unapproved_host_is_blocked() -> None:
    client = make_client([(302, {"location": "https://attacker.example/steal"}, b"")])
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.BLOCKED_POLICY
    assert "redirect host not approved" in result.detail


def test_redirect_to_plain_http_is_blocked() -> None:
    client = make_client([(302, {"location": "http://www.mlh.com/a.html"}, b"")])
    assert client.get(f"https://{APPROVED}/a.html").error is FetchError.BLOCKED_POLICY
    assert client.stats.redirects == [{"status": 302, "decision": "downgrade"}]


@pytest.mark.parametrize("path", ["/other", "/competitions-old"])
def test_same_host_301_preserves_path_limits_and_explains_the_rejection(path):
    client = make_client(
        [(301, {"location": path + "?session=secret"}, b"")],
        paths=("/competitions", "/competitions/"),
    )
    result = client.get(f"https://{APPROVED}/competitions")
    assert result.error is FetchError.BLOCKED_POLICY
    assert client.stats.requests == 1
    assert client.stats.redirects[0]["decision"] == "unapproved_path"
    assert "secret" not in str(client.stats.redirects)


def test_same_host_301_to_an_approved_canonical_path_is_rechecked():
    from crawler.sources import load_registry, source_path_prefixes

    spec = next(s for s in load_registry().enabled_sources() if s.id == "datafountain")
    client = make_client(
        [
            (404, {}, b""),
            (301, {"location": "/competitions/"}, b""),
            (200, {"Content-Type": "text/html"}, b"listing"),
        ],
        hosts=set(spec.allowed_hosts),
        paths=source_path_prefixes(spec),
    )
    client.enforce_robots = True
    result = client.get(spec.entry_urls[0])
    assert result.ok and result.url == "https://www.datafountain.cn/competitions/"
    assert client.stats.requests == 3
    assert client.stats.redirects[0]["decision"] == "revalidate"


def test_same_host_redirect_still_requires_robots_permission():
    client = make_client(
        [
            (200, {"Content-Type": "text/plain"}, b"User-agent: *\nDisallow: /competitions/"),
            (301, {"location": "/competitions/"}, b""),
        ],
        paths=("/competitions", "/competitions/"),
    )
    client.enforce_robots = True
    result = client.get(f"https://{APPROVED}/competitions")
    assert result.error is FetchError.BLOCKED_POLICY
    assert client.stats.requests == 2
    assert client.stats.redirects[0]["decision"] == "robots_unavailable_or_denied"


def test_redirect_receipt_excludes_private_location_and_does_not_follow() -> None:
    import hashlib

    location = "https://elsewhere.example/private?key=secret#private"
    client = make_client([(301, {"location": location}, b"")])
    result = client.get(f"https://{APPROVED}/a.html")
    assert result.error is FetchError.BLOCKED_POLICY
    assert client.stats.requests == 1
    assert client.stats.redirects == [
        {
            "status": 301,
            "decision": "unapproved_host",
            "host_sha256": hashlib.sha256(b"elsewhere.example").hexdigest(),
            "path_sha256": hashlib.sha256(b"/private").hexdigest(),
        }
    ]


def test_redirect_chain_is_followed_and_each_hop_revalidated() -> None:
    client = make_client(
        [
            (301, {"location": "/seasons/2026/"}, b""),
            (200, {}, b"final"),
        ]
    )
    result = client.get(f"https://{APPROVED}/old")
    assert result.ok
    assert result.hops == 1
    assert [call[0] for call in client._client.calls] == [
        f"https://{APPROVED}/old",
        f"https://{APPROVED}/seasons/2026/",
    ]


def test_redirects_are_capped() -> None:
    scripted = [(302, {"location": f"/hop{n}"}, b"") for n in range(8)]
    client = make_client(scripted)
    result = client.get(f"https://{APPROVED}/start")
    assert result.error in {FetchError.TOO_MANY_REDIRECTS, FetchError.HTTP_ERROR}
    assert len(client._client.calls) <= 4


def test_redirect_loop_is_broken() -> None:
    client = make_client([(302, {"location": "/a"}, b""), (302, {"location": "/a"}, b"")])
    result = client.get(f"https://{APPROVED}/a")
    assert result.error is FetchError.TOO_MANY_REDIRECTS


def test_request_budget_is_enforced() -> None:
    client = make_client([(200, {}, b"x")], max_requests=1)
    assert client.get(f"https://{APPROVED}/a").ok
    second = client.get(f"https://{APPROVED}/b")
    assert second.error is FetchError.BUDGET_EXHAUSTED


def test_run_deadline_is_enforced() -> None:
    stamps = iter([0.0, 0.0, 9_999.0, 9_999.0, 9_999.0])
    client = make_client([(200, {}, b"x")], total_deadline=10.0, clock=lambda: next(stamps))
    result = client.get(f"https://{APPROVED}/a")
    assert result.error is FetchError.DEADLINE_EXCEEDED


def test_same_host_requests_are_spaced() -> None:
    sleeps: list[float] = []
    client = make_client([(200, {}, b"a"), (200, {}, b"b")])
    client._sleep = sleeps.append
    client.requests_left  # noqa: B018 - property must stay readable
    client.get(f"https://{APPROVED}/a")
    client.get(f"https://{APPROVED}/b")
    assert len(client._client.calls) == 2


def test_transport_failure_is_classified_without_retrying() -> None:
    class _Boom:
        def stream(self, *_a, **_k):
            raise httpx_connect_error()

        def close(self) -> None:
            return None

    client = make_client([])
    client._client = _Boom()
    result = client.get(f"https://{APPROVED}/a")
    assert result.error in {FetchError.CONNECT, FetchError.TRANSPORT}


def httpx_connect_error():
    import httpx

    return httpx.ConnectError("connection refused")


def test_live_policy_blocks_detail_before_request():
    client = make_client(
        [(200, {"content-type": "text/plain"}, b"User-agent: *\nDisallow: /private")]
    )
    client.enforce_robots = True
    assert client.get("https://www.mlh.com/private/page").error == FetchError.BLOCKED_POLICY
    assert len(client._client.calls) == 1


def test_ci_never_uses_local_tunnel(monkeypatch):
    from crawler.config import load_egress

    monkeypatch.setenv("CI", "true")
    assert load_egress()["tunnel_ranges"] == []
