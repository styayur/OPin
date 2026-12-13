"""URL parsing, hardening and normalization.

Two distinct jobs live here:

* :func:`validate_public_url` — used on anything that reaches the portal or the
  public data files. A URL is only usable if it is HTTPS, has no credentials,
  no control characters, and an exact host we can reason about.
* :func:`normalize_url` — used for identity/dedup, where cosmetic differences
  in the same page URL must collapse.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit, urlunsplit

from crawler.security.network import is_public_name

ALLOWED_SCHEMES: frozenset[str] = frozenset({"https"})
DEFAULT_PORTS: dict[str, int] = {"https": 443, "http": 80}

# Anything we must never turn into an anchor href, regardless of how it is encoded.
DANGEROUS_SCHEMES: frozenset[str] = frozenset(
    {"javascript", "data", "file", "ftp", "gopher", "mailto", "blob", "vbscript", "ws", "wss"}
)

_CONTROL_RE = re.compile(r"[\x00-\x20\x7f]")
_HOST_RE = re.compile(
    r"^(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$"
)
_TRACKING_PARAM_RE = re.compile(
    r"^(?:utm_[a-z0-9]+|ga_[a-z0-9]+|gclid|fbclid|mc_[a-z0-9]+|ref|referrer|spm)$", re.I
)
_SCHEME_PREFIX_RE = re.compile(r"^[a-z][a-z0-9+.\-]*:", re.I)
# Leading labels that name the same site in a different dress.
_VOLUNTARY_LABELS = ("www", "m", "wap", "en", "mobile")


class UnsafeURL(ValueError):
    """Raised when a URL must not be fetched, stored or linked."""


class URLParts:
    __slots__ = ("fragment", "host", "path", "port", "query", "scheme")

    def __init__(
        self, scheme: str, host: str, port: int, path: str, query: str, fragment: str
    ) -> None:
        self.scheme = scheme
        self.host = host
        self.port = port
        self.path = path
        self.query = query
        self.fragment = fragment

    @property
    def origin(self) -> str:
        return (
            f"{self.scheme}://{self.host}"
            if self.port == DEFAULT_PORTS[self.scheme]
            else (f"{self.scheme}://{self.host}:{self.port}")
        )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"URLParts({self.origin}{self.path}?{self.query})"


def parse_url(url: str, *, require_https: bool = True, allow_http: bool = False) -> URLParts:
    """Split and harden a URL. Never use :func:`urllib.parse.urlsplit` alone here."""
    if not isinstance(url, str):
        raise UnsafeURL("url must be a string")
    raw = url.strip()
    if not raw:
        raise UnsafeURL("empty url")
    if _CONTROL_RE.search(raw):
        raise UnsafeURL("url contains control characters or whitespace")
    if len(raw) > 2048:
        raise UnsafeURL("url exceeds 2048 characters")

    try:
        split = urlsplit(raw)
    except ValueError as exc:
        raise UnsafeURL(f"unparseable url: {exc}") from exc

    scheme = (split.scheme or "").lower()
    if scheme in DANGEROUS_SCHEMES:
        raise UnsafeURL(f"forbidden scheme '{scheme}:'")
    if scheme not in {"https", "http"}:
        raise UnsafeURL(f"unsupported scheme '{scheme or '(none)'}:'")
    if scheme == "http" and not allow_http:
        if require_https:
            raise UnsafeURL("plain HTTP is not allowed for approved content")

    if split.username or split.password:
        raise UnsafeURL("url must not embed credentials")

    host = (split.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeURL("url has no host")
    if _looks_like_ip_literal(host):
        raise UnsafeURL("IP literal targets are not permitted; a named host is required")
    if not is_public_name(host):
        # Loopback, .local/.internal, single-label LAN names and IP spellings all
        # mean "somewhere inside the network", which is never an approved source.
        raise UnsafeURL(f"host is not a public site name: {host!r}")
    if "_" in host or not _HOST_RE.match(host):
        raise UnsafeURL(f"invalid host name: {host!r}")

    try:
        port = split.port
    except ValueError as exc:
        raise UnsafeURL(f"invalid port: {exc}") from exc
    if port is None:
        port = DEFAULT_PORTS[scheme]
    if port != DEFAULT_PORTS[scheme]:
        raise UnsafeURL(f"non-default port {port} is not permitted")

    path = split.path or "/"
    return URLParts(scheme, host, port, path, split.query, split.fragment)


def _looks_like_ip_literal(host: str) -> bool:
    bare = host.strip("[]")
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{1,3}){3}", bare):
        return True
    return ":" in bare


def validate_public_url(url: str, *, require_https: bool = True) -> str:
    """Return a canonical URL string suitable for public output, or raise."""
    parts = parse_url(url, require_https=require_https, allow_http=not require_https)
    return _rebuild(parts, fragment=False)


def is_clickable(url: str | None) -> bool:
    """Whether the portal may render this as an anchor."""
    if not url:
        return False
    try:
        validate_public_url(url)
    except UnsafeURL:
        return False
    return True


def unsafe_reason(url: str | None) -> str | None:
    """Why a URL is not clickable, for risk reporting."""
    if not url:
        return "missing"
    try:
        validate_public_url(url)
    except UnsafeURL as exc:
        return str(exc)
    return None


def normalize_url(url: str, *, strip_tracking: bool = True) -> str:
    """Canonical form used as a dedup key.

    Keeps path case, keeps meaningful query parameters, drops the fragment and
    cosmetic noise. Does not resolve redirects.
    """
    try:
        parts = parse_url(url, require_https=False, allow_http=True)
    except UnsafeURL:
        return url.strip()
    query = ""
    if parts.query:
        kept = []
        for pair in parts.query.split("&"):
            key = pair.split("=", 1)[0]
            if strip_tracking and _TRACKING_PARAM_RE.match(key):
                continue
            if pair:
                kept.append(pair)
        query = "&".join(sorted(kept))
    path = parts.path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    if path.lower().endswith("index.html"):
        path = path[: -len("index.html")] or "/"
    return _rebuild(parts, fragment=False, path=path, query=query)


def _rebuild(
    parts: URLParts, *, fragment: bool, path: str | None = None, query: str | None = None
) -> str:
    netloc = (
        parts.host if parts.port == DEFAULT_PORTS[parts.scheme] else f"{parts.host}:{parts.port}"
    )
    return urlunsplit(
        (
            parts.scheme,
            netloc,
            path if path is not None else parts.path,
            query if query is not None else parts.query,
            parts.fragment if fragment else "",
        )
    )


def _bare_host(host: str) -> str:
    labels = host.split(".")
    if len(labels) > 2 and labels[0] in _VOLUNTARY_LABELS:
        labels = labels[1:]
    return ".".join(labels)


def same_site(host: str, base_host: str) -> bool:
    """Whether a link stays on the site it was found on, subdomains included."""
    a, b = _bare_host(host), _bare_host(base_host)
    return a == b or a.endswith("." + b) or b.endswith("." + a)


def resolve_href(base: str, href: str) -> str | None:
    """Absolute-ize a document link; return ``None`` for anything unsafe.

    Discovery never leaves the originating site: a link to another host is a new
    crawl target, and new targets require a registry entry, not a page's say-so.
    """
    if not href:
        return None
    candidate = href.strip()
    if candidate.startswith("#") or candidate.lower().startswith("mailto:"):
        return None
    if _SCHEME_PREFIX_RE.match(candidate):
        try:
            parts = parse_url(candidate, require_https=True)
        except UnsafeURL:
            return None
        base_parts = parse_url(base, require_https=False, allow_http=True)
        return candidate if same_site(parts.host, base_parts.host) else None
    base_parts = parse_url(base, require_https=False, allow_http=True)
    # urljoin performs the RFC 3986 dot-segment removal that a hand-rolled
    # prefix concatenation gets wrong ("../x" must leave the current directory).
    candidate = urljoin(base_parts.origin + base_parts.path, candidate)
    try:
        resolved = parse_url(candidate, require_https=True)
    except UnsafeURL:
        return None
    if not same_site(resolved.host, base_parts.host):
        return None
    return _rebuild(resolved, fragment=False)


__all__ = [
    "DANGEROUS_SCHEMES",
    "URLParts",
    "UnsafeURL",
    "is_clickable",
    "normalize_url",
    "parse_url",
    "resolve_href",
    "same_site",
    "unsafe_reason",
    "validate_public_url",
]
