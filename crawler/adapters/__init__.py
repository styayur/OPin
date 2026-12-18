"""Adapter lookup. A registry entry names an adapter; nothing imports one directly."""

from __future__ import annotations

from crawler.adapters.base import Adapter, Entry, Parsed
from crawler.adapters.html import HtmlAdapter
from crawler.adapters.markdown import MarkdownTableAdapter
from crawler.adapters.programmes import ProgrammeAdapter

ADAPTERS: dict[str, Adapter] = {
    "programme": ProgrammeAdapter(),
    "md_table": MarkdownTableAdapter(),
    "html_list": HtmlAdapter("html_list", flavour="list"),
    "html_cards": HtmlAdapter("html_cards", flavour="cards"),
    "html_channel": HtmlAdapter("html_channel", flavour="channel"),
}


class UnknownAdapter(KeyError):
    pass


def get_adapter(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError as exc:
        raise UnknownAdapter(
            f"no adapter named {name!r}; registered: {', '.join(sorted(ADAPTERS))}"
        ) from exc


__all__ = ["ADAPTERS", "Adapter", "Entry", "Parsed", "UnknownAdapter", "get_adapter"]
