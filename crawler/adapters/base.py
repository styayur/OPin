"""Adapter contract: pure parsers that never touch a socket.

An adapter turns a document into (a) the entry links a listing advertises and
(b) the readable fields of a detail page. Everything that decides *whether* to
fetch lives in the pipeline and the guarded client, so adding an adapter cannot
accidentally add a network path.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol

from bs4 import BeautifulSoup

from crawler.models.source import SourceSpec
from crawler.security.urls import UnsafeURL, parse_url, resolve_href

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.\-]*://", re.I)

# Logical field names the pipeline understands. An adapter may fill any subset;
# a value it cannot read stays absent rather than guessed.
FIELD_NAMES: frozenset[str] = frozenset(
    {
        "title",
        "published",
        "registration_opens",
        "registration_deadline",
        "submission_deadline",
        "event_start",
        "event_end",
        "fee",
        "prize",
        "organizer",
        "location",
        "status",
        "apply_url",
    }
)


@dataclass(slots=True)
class Entry:
    """One row of a listing page."""

    url: str
    title: str
    published: str | None = None
    fields: dict[str, str] = field(default_factory=dict)
    listing_url: str = ""

    def __post_init__(self) -> None:
        self.title = " ".join(self.title.split())
        if self.published:
            self.published = " ".join(self.published.split())


@dataclass(slots=True)
class Parsed:
    """What a detail document says, as plain text plus where each value was seen."""

    url: str
    title: str | None = None
    body: str = ""
    meta: str | None = None
    fields: dict[str, str] = field(default_factory=dict)
    field_urls: dict[str, str] = field(default_factory=dict)
    apply_url: str | None = None

    def observed_at_field(self, name: str) -> str:
        """The URL that actually showed the value, for evidence that can be re-checked."""
        return self.field_urls.get(name, self.url)


def make_soup(markup: str) -> BeautifulSoup:
    return BeautifulSoup(markup or "", "lxml")


def text_of(node, *, limit: int = 400) -> str:
    """Collapsed plain text. Markup never survives this function."""
    if node is None:
        return ""
    raw = node.get_text(" ", strip=True)
    return " ".join(raw.split())[:limit]


def select_text(soup: BeautifulSoup, selector: str | None, *, limit: int = 400) -> str:
    if not selector:
        return ""
    node = soup.select_one(selector)
    return text_of(node, limit=limit)


def meta_content(soup: BeautifulSoup, name: str | None) -> str:
    if not name:
        return ""
    tag = soup.find("meta", attrs={"name": name}) or soup.find("meta", attrs={"property": name})
    return " ".join((tag.get("content") or "").split()) if tag else ""


def resolve(href: str | None, base_url: str, spec: SourceSpec) -> str | None:
    """Absolute HTTPS URL this source is allowed to fetch, else ``None``.

    Same-site links resolve through :func:`resolve_href`, which already rejects
    unsafe shapes and other sites. A link to a *different* host is accepted only
    when that host is named in the registry entry, so a second MLH domain works
    without a page ever inventing a new crawl target.
    """
    if not href:
        return None
    # A sibling subdomain can be same-site but still absent from the approved
    # source. Check the final host even when the resolver accepted the link.
    candidate = resolve_href(base_url, href) or href.strip()
    if not _SCHEME_RE.match(candidate):
        return None
    try:
        parts = parse_url(candidate, require_https=True)
    except UnsafeURL:
        return None
    return candidate if parts.host in set(spec.allowed_hosts) else None


def clean(value: str | None) -> str | None:
    if not value:
        return None
    out = " ".join(value.split())
    return out or None


class Adapter(Protocol):
    name: str

    def entries(self, spec: SourceSpec, text: str, base_url: str) -> list[Entry]: ...

    def detail(self, spec: SourceSpec, text: str, url: str) -> Parsed: ...


__all__ = [
    "FIELD_NAMES",
    "Adapter",
    "Entry",
    "Parsed",
    "clean",
    "make_soup",
    "meta_content",
    "resolve",
    "select_text",
    "text_of",
]
