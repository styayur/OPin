"""The only place in the product that opens a network connection.

Adapters receive a :class:`RestrictedClient`; they never build their own
session, so rate limiting, host allowlisting, IP pinning, response caps and the
request budget cannot be forgotten or bypassed by a new adapter.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
import ssl
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

import httpcore
import httpx

from crawler.brand import BRAND, user_agent
from crawler.receipts import retry_at, transport
from crawler.security.network import BlockedTarget, GuardPolicy, filter_addresses

DEFAULT_MAX_BYTES = 1_500_000
DEFAULT_CONNECT_TIMEOUT = 6.0
DEFAULT_READ_TIMEOUT = 15.0
DEFAULT_TOTAL_DEADLINE = 240.0
MAX_REDIRECTS = 3
RETRYABLE_STATUS = frozenset({500, 502, 503, 504})
HARD_STOP_STATUS = frozenset({401, 402, 403, 407, 451})
RETRY_AFTER_MAX = 30.0
# httpx decodes these with stdlib zlib only. Brotli and zstd are deliberately not
# advertised: a body we cannot unzip is worse than a slightly larger plain one.
DECODABLE_ENCODINGS = frozenset({"", "identity", "gzip", "x-gzip", "deflate"})
_CHARSET_RE = re.compile(r"charset\s*=\s*['\"]?([a-zA-Z0-9_\-]+)", re.I)


class FetchError(StrEnum):
    """Machine-readable reasons a fetch produced no usable document."""

    BLOCKED_POLICY = "blocked_policy"
    ACCESS_DENIED = "access_denied"
    RATE_LIMITED = "rate_limited"
    TIMEOUT = "timeout"
    CONNECT = "connect"
    HTTP_ERROR = "http_error"
    OVERSIZE = "oversize"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    BUDGET_EXHAUSTED = "budget_exhausted"
    DEADLINE_EXCEEDED = "deadline_exceeded"
    TRANSPORT = "transport"
    UNSUPPORTED_ENCODING = "unsupported_encoding"


class UnsafeConfigurationError(RuntimeError):
    """The pinned HTTP stack no longer routes connections through the guard."""


class _GuardedBackend(httpcore.SyncBackend):
    """SyncBackend that connects only to pre-validated public addresses."""

    def __init__(self, policy: GuardPolicy) -> None:
        super().__init__()
        self.policy = policy
        self.enforce_robots = False
        self._rules: dict[str, str | None] = {}
        self.pinned: list[tuple[str, str, str]] = []
        self.tunnel_hits = 0

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options=None,
    ) -> httpcore.NetworkStream:
        if local_address is not None:
            raise BlockedTarget("binding to an explicit local address is not permitted")
        if port != 443:
            raise BlockedTarget(f"only port 443 may be contacted, got {port}")

        # Resolve + filter here, then dial the literal address we checked. Because
        # a numeric address needs no lookup, a second DNS answer cannot move this
        # connection (no rebinding window), and TLS still verifies the real
        # hostname: httpcore passes server_hostname from the URL origin, not from
        # the value we hand to connect_tcp.
        candidates = filter_addresses(host, port, self.policy)
        last_error: Exception | None = None
        for _family, _socktype, _proto, _canon, sockaddr in candidates:
            literal = sockaddr[0].split("%", 1)[0]
            verdict = self.policy.classify(ipaddress.ip_address(literal))
            try:
                stream = super().connect_tcp(literal, port, timeout, socket_options=socket_options)
            except (OSError, httpcore.ConnectError) as exc:
                last_error = exc
                continue
            self.pinned.append((host, literal, verdict))
            if verdict == "tunnel":
                self.tunnel_hits += 1
            return stream
        raise httpcore.ConnectError(
            f"could not reach any approved address for {host!r}: {last_error}"
        )

    def egress_mode(self) -> str:
        """How the pinned addresses were reached.

        ``direct`` — public addresses validated by this program.
        ``tunnel`` — every connection landed in a configured fake-IP proxy range,
        so the final destination is chosen by that proxy.
        ``mixed`` / ``none`` — both kinds seen, or no connection attempted.
        """
        if not self.pinned:
            return "none"
        tunnel = sum(1 for *_x, verdict in self.pinned if verdict == "tunnel")
        if tunnel == 0:
            return "direct"
        if tunnel == len(self.pinned):
            return "tunnel"
        return "mixed"


def _install_guard(transport: httpx.HTTPTransport, policy: GuardPolicy) -> _GuardedBackend:
    """Route the pinned httpcore pool through :class:`_GuardedBackend`.

    ``httpx.HTTPTransport`` does not expose ``network_backend``, so the pool's
    backend is replaced once, here, and verified. Connections read the backend
    when they are created, which happens on the first request — after the swap.
    If a future dependency stops offering this seam, this raises instead of
    silently sending unguarded traffic.
    """
    backend = _GuardedBackend(policy)
    pool = getattr(transport, "_pool", None)
    if pool is None or not isinstance(
        getattr(pool, "_network_backend", None), httpcore.SyncBackend
    ):
        raise UnsafeConfigurationError(
            "httpx internals changed; refusing to fetch without the IP-pinning guard "
            f"(httpx={httpx.__version__}, httpcore={httpcore.__version__})"
        )
    pool._network_backend = backend
    if getattr(pool, "_network_backend", None) is not backend:
        raise UnsafeConfigurationError("network guard could not be installed")
    return backend


@dataclass(slots=True)
class FetchResult:
    url: str
    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None
    encoding: str = "utf-8"
    content_hash: str | None = None
    not_modified: bool = False
    error: FetchError | None = None
    detail: str = ""
    hops: int = 0
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.error is None and self.status == 200 and self.body is not None

    @property
    def media_type(self) -> str:
        return self.headers.get("content-type", "").split(";", 1)[0].strip().lower()

    def text(self) -> str:
        if self.body is None:
            return ""
        return self.body.decode(self.encoding, errors="replace")


@dataclass(slots=True)
class ClientStats:
    requests: int = 0
    bytes_read: int = 0
    not_modified: int = 0
    blocked: int = 0
    failed: int = 0
    redirects: list[dict] = field(default_factory=list)
    responses: list[dict] = field(default_factory=list)
    retry_until: str | None = None


class RestrictedClient:
    """Conditional-GET-capable HTTP fetcher with a hard egress and budget policy."""

    def __init__(
        self,
        policy: GuardPolicy,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        max_requests: int = 15,
        requests_per_second: float = 1.0,
        max_redirects: int = MAX_REDIRECTS,
        total_deadline: float = DEFAULT_TOTAL_DEADLINE,
        user_agent: str | None = None,
        sleep: callable = time.sleep,
        clock: callable = time.monotonic,
    ) -> None:
        self.policy = policy
        self.enforce_robots = False
        self._rules: dict[str, str | None] = {}
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.min_interval = 1.0 / max(requests_per_second, 0.05)
        self.budget = max_requests
        self.stats = ClientStats()
        self._sleep = sleep
        self._clock = clock
        self._started_at = clock()
        self.total_deadline = total_deadline
        self._last_hit: dict[str, float] = {}
        self._ua = user_agent or globals()["user_agent"](BRAND)

        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        # verify is on: no code path in this project may disable certificate checks.
        self._transport = httpx.HTTPTransport(
            verify=context,
            retries=0,
            http2=False,
            limits=httpx.Limits(max_connections=2, max_keepalive_connections=1),
        )
        self._backend = _install_guard(self._transport, policy)
        self._client = httpx.Client(
            transport=self._transport,
            follow_redirects=False,
            trust_env=False,  # never inherit proxy/credential settings from the environment
            timeout=httpx.Timeout(
                connect=DEFAULT_CONNECT_TIMEOUT, read=DEFAULT_READ_TIMEOUT, write=5.0, pool=5.0
            ),
            headers={
                "User-Agent": self._ua,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "*/*",
            },
        )

    # -- introspection -----------------------------------------------------
    @property
    def requests_left(self) -> int:
        return max(self.budget, 0)

    def guard_is_active(self) -> bool:
        return self._transport._pool._network_backend is self._backend

    def egress_mode(self) -> str:
        """direct / tunnel / mixed / none — reported in status.json and the run log."""
        return self._backend.egress_mode()

    def _allowed(self, parts) -> bool:
        from crawler.sources import robots_decision

        host = parts.host
        if host not in self._rules:
            self._rules[host] = None
            response = self.get(f"https://{host}/robots.txt")
            if response.status in {404, 410}:
                self._rules[host] = ""
            elif response.ok and response.status == 200 and response.media_type == "text/plain":
                policy = response.text()
                delays = re.findall(r"(?im)^crawl-delay:\s*([0-9.]+)", policy)
                if delays:
                    self.min_interval = max(self.min_interval, *map(float, delays))
                self._rules[host] = policy
        rules = self._rules[host]
        target = parts.path + ("?" + parts.query if parts.query else "")
        return rules is not None and robots_decision(rules, target, self._ua.split("/")[0])[0]

    # -- request path ------------------------------------------------------
    def get(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchResult:
        started = self._clock()
        result = FetchResult(url=url)
        current = url
        seen: set[str] = set()

        for hop in range(self.max_redirects + 1):
            if hop:
                etag = last_modified = None
            result.hops = hop
            if current in seen:
                result.error = FetchError.TOO_MANY_REDIRECTS
                result.detail = "redirect loop"
                break
            seen.add(current)
            result, stop = self._attempt(current, result, etag=etag, last_modified=last_modified)
            if stop:
                break
            if current.endswith("/robots.txt"):
                result.error = FetchError.BLOCKED_POLICY
                result.detail = "robots redirect needs policy review"
                break
            # The hop was a redirect that passed re-validation: continue from the
            # new target, otherwise the loop below would see the old URL twice.
            current = result.url
        else:
            result.error = FetchError.TOO_MANY_REDIRECTS
            result.detail = f"more than {self.max_redirects} redirects"

        result.elapsed_ms = int((self._clock() - started) * 1000)
        return result

    def search(self, url: str, *, payload: dict) -> FetchResult:
        """Read-only public searches. Never forward a POST across a redirect."""
        if not self.enforce_robots or url.partition("?")[0] not in {
            "https://api.grants.gov/v1/api/search2",
            "https://api.tech.ec.europa.eu/search-api/prod/rest/search",
        }:
            raise BlockedTarget("Unregistered search")
        result, stop = self._attempt(
            url, FetchResult(url=url), etag=None, last_modified=None, search=payload
        )
        if not stop:
            result.error = FetchError.BLOCKED_POLICY
            result.detail = "Search redirect denied"
        return result

    def _attempt(
        self,
        url: str,
        result: FetchResult,
        *,
        etag: str | None,
        last_modified: str | None,
        search: dict | None = None,
    ):
        from crawler.security.urls import parse_url

        if self.budget <= 0:
            result.error = FetchError.BUDGET_EXHAUSTED
            result.detail = "per-run request budget exhausted"
            self.stats.blocked += 1
            return result, True
        if self._clock() - self._started_at > self.total_deadline:
            result.error = FetchError.DEADLINE_EXCEEDED
            result.detail = "run deadline exceeded"
            return result, True
        trace = self.stats.redirects[-1] if result.hops and self.stats.redirects else None
        stage = "invalid"
        try:
            parts = parse_url(url, require_https=True)
            stage = "unapproved_host"
            self.policy.check_host(parts.host)
            stage = "unapproved_path"
            self.policy.check_path(parts.path)
            stage = "robots_unavailable_or_denied"
            if self.enforce_robots and parts.path != "/robots.txt":
                if not self._allowed(parts) or self.min_interval > self.total_deadline:
                    raise BlockedTarget("robots policy unavailable or denied")
                if self.budget <= 0 or self._clock() - self._started_at >= self.total_deadline:
                    stage = "policy_budget"
                    raise BlockedTarget("budget spent on policy review")
        except (BlockedTarget, ValueError) as exc:
            result.error = FetchError.BLOCKED_POLICY
            if trace is not None:
                trace["decision"] = stage
            result.detail = str(exc)
            self.stats.blocked += 1
            return result, True

        self._throttle(parts.host)
        if self._clock() - self._started_at >= self.total_deadline:
            result.error = FetchError.DEADLINE_EXCEEDED
            return result, True
        self.budget -= 1
        self.stats.requests += 1

        requested = datetime.now(UTC).isoformat()
        self.stats.responses.append(transport(url, None, requested, ""))
        headers = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        try:
            method = "POST" if search is not None else "GET"
            options = {}
            if search is not None:
                options["json" if parts.host == "api.grants.gov" else "files"] = search
            with self._client.stream(method, url, headers=headers, **options) as response:
                result.status = response.status_code
                result.headers = {k.lower(): v for k, v in response.headers.items()}
                result.url = str(response.url)
                self.stats.responses[-1] = transport(
                    result.url, result.status, requested, result.media_type
                )
                if response.status_code in {429, 503}:
                    until = retry_at(result.headers.get("retry-after"), datetime.now(UTC))
                    if until:
                        self.budget = 0
                        self.stats.retry_until = until
                # A server-supplied Content-Length above the cap stops us before reading.
                declared = result.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > self.max_bytes:
                    result.error = FetchError.OVERSIZE
                    result.detail = f"declared {declared} bytes exceeds cap {self.max_bytes}"
                    self.stats.failed += 1
                    return result, True

                offered = result.headers.get("content-encoding", "").strip().lower()
                if offered not in DECODABLE_ENCODINGS:
                    # Declaring it is the server's choice; reading it is ours to refuse.
                    result.error = FetchError.UNSUPPORTED_ENCODING
                    result.detail = f"content-encoding {offered!r} cannot be decoded"
                    self.stats.failed += 1
                    return result, True

                if response.status_code == 304:
                    result.not_modified = True
                    self.stats.not_modified += 1
                    return result, True

                if response.status_code in HARD_STOP_STATUS or response.status_code == 429:
                    self.budget = 0
                if response.status_code in HARD_STOP_STATUS:
                    result.error = FetchError.ACCESS_DENIED
                    result.detail = (
                        f"HTTP {response.status_code}; collection for this source is stopping"
                    )
                    self.stats.failed += 1
                    return result, True

                if response.status_code == 429:
                    result.error = FetchError.RATE_LIMITED
                    result.detail = self._rate_limit_note(result.headers)
                    self.stats.failed += 1
                    return result, True

                if response.status_code >= 500:
                    result.error = FetchError.HTTP_ERROR
                    result.detail = f"HTTP {response.status_code}"
                    self.stats.failed += 1
                    return result, True

                if 300 <= response.status_code < 400:
                    location = response.headers.get("location")
                    if not location:
                        result.error = FetchError.HTTP_ERROR
                        result.detail = f"{response.status_code} without Location"
                        return result, True
                    result = self._resolve_redirect(url, location, result)
                    if result.error is not None:
                        return result, True
                    return result, False  # continue the hop loop with the new URL

                if response.status_code != 200:
                    result.error = FetchError.HTTP_ERROR
                    result.detail = f"unexpected HTTP {response.status_code}"
                    self.stats.failed += 1
                    return result, True

                chunks: list[bytes] = []
                total = 0
                try:
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        self.stats.bytes_read += len(chunk)
                        if total > self.max_bytes:
                            result.error = FetchError.OVERSIZE
                            result.detail = f"stream exceeded {self.max_bytes} bytes"
                            self.stats.failed += 1
                            return result, True
                        chunks.append(chunk)
                except httpx.HTTPError as exc:
                    result.error = FetchError.TRANSPORT
                    result.detail = f"stream aborted: {type(exc).__name__}"
                    self.stats.failed += 1
                    return result, True

                result.body = b"".join(chunks)
                result.encoding = self._detect_encoding(result.headers, result.body)
                result.content_hash = hashlib.sha256(result.body).hexdigest()
                self.stats.responses[-1]["sha256"] = result.content_hash
                return result, True

        except (TimeoutError, httpx.TimeoutException) as exc:
            result.error = FetchError.TIMEOUT
            result.detail = f"timeout after {type(exc).__name__}"
            self.stats.failed += 1
            return result, True
        except BlockedTarget as exc:
            result.error = FetchError.BLOCKED_POLICY
            result.detail = str(exc)
            self.stats.blocked += 1
            return result, True
        except httpx.HTTPError as exc:
            result.error = FetchError.CONNECT
            result.detail = f"{type(exc).__name__}: {str(exc)[:180]}"
            self.stats.failed += 1
            return result, True

    def _resolve_redirect(self, origin: str, location: str, result: FetchResult) -> FetchResult:
        from crawler.security.urls import UnsafeURL, parse_url

        # A receipt must distinguish an unsafe Location from an unapproved
        # origin without echoing URLs, credentials, query strings or fragments.
        trace = {"status": result.status, "decision": "invalid"}
        self.stats.redirects.append(trace)
        try:
            target = httpx.URL(origin).join(location)
            if target.scheme == "http":
                trace["decision"] = "downgrade"
            parts = parse_url(str(target), require_https=True)
        except (UnsafeURL, ValueError, httpx.InvalidURL) as exc:
            result.error = FetchError.BLOCKED_POLICY
            result.detail = f"redirect target rejected: {exc}"
            self.stats.blocked += 1
            return result
        trace.update(
            host_sha256=hashlib.sha256(parts.host.encode()).hexdigest(),
            path_sha256=hashlib.sha256(parts.path.encode()).hexdigest(),
        )
        try:
            self.policy.check_host(httpx.URL(target).host.lower())
        except BlockedTarget as exc:
            trace["decision"] = "unapproved_host"
            result.error = FetchError.BLOCKED_POLICY
            result.detail = f"redirect host not approved: {exc}"
            self.stats.blocked += 1
            return result
        trace["decision"] = "robots_review" if origin.endswith("/robots.txt") else "revalidate"
        result.url = str(target)
        return result

    def _rate_limit_note(self, headers: dict[str, str]) -> str:
        raw = headers.get("retry-after", "")
        if raw.isdigit():
            seconds = int(raw)
            if seconds > RETRY_AFTER_MAX:
                return f"Retry-After {seconds}s exceeds the {RETRY_AFTER_MAX}s allowance; stopping"
            self._sleep(seconds)
            return f"Retry-After {seconds}s honored, but the run stops to stay within budget"
        return "HTTP 429 without a numeric Retry-After"

    def _throttle(self, host: str) -> None:
        now = self._clock()
        previous = self._last_hit.get(host)
        if previous is not None:
            wait = self.min_interval - (now - previous)
            if wait > 0:
                self._sleep(wait)
        self._last_hit[host] = self._clock()

    @staticmethod
    def _detect_encoding(headers: dict[str, str], body: bytes) -> str:
        match = _CHARSET_RE.search(headers.get("content-type", ""))
        if match:
            return match.group(1).lower()
        head = body[:2048].decode("ascii", errors="ignore").lower()
        meta = re.search(r'charset\s*=\s*["\']?([a-z0-9_\-]+)', head)
        if meta:
            return meta.group(1)
        if body[:3] == b"\xef\xbb\xbf":
            return "utf-8-sig"
        return "utf-8"

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> RestrictedClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


__all__ = [
    "FetchError",
    "FetchResult",
    "RestrictedClient",
    "UnsafeConfigurationError",
    "user_agent",
]
