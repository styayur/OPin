"""Config-driven HTML adapters.

Three registry names, one implementation, because the sites differ in *shape*,
not in kind: a plain ``li`` list, a card grid that already carries prize and
deadline text, and a channel page whose title sits outside the date span. What
each site needs is expressed in ``adapter_config``, so a redesign means editing
JSON rather than adding another class.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from crawler.adapters.base import (
    Entry,
    Parsed,
    clean,
    make_soup,
    meta_content,
    resolve,
    select_text,
    text_of,
)
from crawler.models.source import SourceSpec

# Card attributes that hold a value the pipeline can use, keyed by config name.
_DATA_FIELD_KEYS = ("event_start", "event_end", "registration_deadline", "submission_deadline")
_BODY_LIMIT = 60_000
_WS = re.compile(r"\s+")
_NOT_AN_ORGANIZER = re.compile(
    r"[:：]|赞助|协办|承办|待(?:定|确认|公布)|未知|不详|暂无|未(?:公布|确定|知)"
    r"|另行通知|见(?:详情|官网|附件)|请(?:关注|参考|查看)|无(?:数据|信息|资料)|后续公告"
    r"|\b(?:sponsors?|sponsored|co-organizer|unknown|tb[acd]|none|null|n/a|pending"
    r"|no (?:data|information)|not (?:stated|available|announced|confirmed|specified)"
    r"|to be (?:announced|confirmed|determined)|see (?:details|website))\b",
    re.I,
)


def _competition_fields(fields, row, cfg):
    # The DataFountain CSS class alone does not establish a role.
    for key, label in (("organizer", "organizer"), ("date_range", "competition date")):
        selector = cfg.get(key + "_selector")
        if not selector:
            continue
        nodes = row.select(selector)
        fields.pop(key, None)
        if len(nodes) != 1:
            continue
        raw = text_of(nodes[0], limit=281)
        match = re.fullmatch(label + r"\s*[:：]\s*(.+)", raw, re.I)
        if key == "date_range" and not match and 0 < len(raw) <= 280:
            # Keep the raw cell for parser replay. Only a labelled quote can date an event.
            fields[key] = raw
        if not match or len(raw) > 280:
            continue
        value = match[1].strip()
        if key == "organizer" and (
            not 2 <= len(value) <= 200
            or not any(c.isalpha() for c in value)
            or _NOT_AN_ORGANIZER.search(value)
        ):
            continue
        fields[key], fields[key + "_quote"] = value, raw


class HtmlAdapter:
    """Read a listing page, then the detail page each row points at."""

    def __init__(self, name: str, *, flavour: str) -> None:
        self.name = name
        self.flavour = flavour

    # -- listing -----------------------------------------------------------
    def entries(self, spec: SourceSpec, text: str, base_url: str) -> list:
        cfg = spec.adapter_config
        soup = make_soup(text)
        rows = soup.select(cfg["row_selector"])
        cap = int(cfg.get("max_rows", 20))
        out = []
        seen: set[str] = set()
        for row in rows[: max(cap * 3, cap)]:
            link = row.select_one(cfg.get("link_selector", "a"))
            if link is None:
                continue
            url = resolve(link.get("href"), base_url, spec)
            if not url or url in seen:
                continue
            from urllib.parse import urlsplit

            if spec.detail_path_prefixes and not urlsplit(url).path.startswith(
                tuple(spec.detail_path_prefixes)
            ):
                continue
            # Channel titles strip the date span from the parsed tree.
            published = self._row_date(row, cfg)
            title = self._row_title(row, link, cfg)
            if not title or len(title) < 4:
                continue
            entry = Entry(
                url=url,
                title=title,
                published=published,
                fields=self._row_fields(row, link, cfg),
                listing_url=base_url,
            )
            if spec.id == "datafountain":
                _competition_fields(entry.fields, row, cfg)
            if (
                spec.id == "drivendata"
                and "practice" in row.get_text(" ", strip=True).lower()
                and "left" in entry.fields.get("submission_deadline", "")
            ):
                entry.fields["practice"] = row.get("data-deadline", "")
            seen.add(url)
            out.append(entry)
            if len(out) >= cap:
                break
        return out

    def _row_title(self, row, link, cfg) -> str:
        attribute = cfg.get("title_attribute")
        if attribute:
            from_attr = clean(link.get(attribute))
            if from_attr:
                return from_attr
        node = row.select_one(cfg["title_selector"]) if cfg.get("title_selector") else None
        if node is not None:
            return self._strip_date_prefix(text_of(node, limit=300), cfg)
        if cfg.get("title_from_text"):
            # Channel pages put the date in a <span> inside the same anchor.
            for span in link.select("span"):
                if _looks_like_date(span.get_text()):
                    span.decompose()
            return clean(text_of(link, limit=300)) or ""
        return clean(text_of(link, limit=300))

    def _strip_date_prefix(self, value: str, cfg) -> str:
        prefix = cfg.get("date_strip_prefix")
        if prefix and value.startswith(prefix):
            return value[len(prefix) :].strip()
        return value

    def _row_date(self, row, cfg) -> str | None:
        selector = cfg.get("date_selector")
        node = row.select_one(selector) if selector else None
        return clean(text_of(node, limit=40)) if node is not None else None

    def _row_fields(self, row, link, cfg) -> dict[str, str]:
        fields: dict[str, str] = {}
        for key, selector in cfg.items():
            if not key.endswith("_selector") or key in (
                "row_selector",
                "link_selector",
                "date_selector",
                "title_selector",
                "body_selector",
            ):
                continue
            logical = _LOGICAL.get(key)
            if not logical:
                continue
            value = select_text(row, selector, limit=200)
            if value:
                fields[logical] = value
        for attr, logical in (cfg.get("card_data_fields") or {}).items():
            if logical in _DATA_FIELD_KEYS:
                raw = row.get(attr) or link.get(attr)
                if isinstance(raw, str) and raw.strip():
                    fields[logical] = raw.strip()
        return fields

    # -- detail ------------------------------------------------------------
    def detail(self, spec: SourceSpec, text: str, url: str) -> Parsed:
        cfg = spec.adapter_config
        soup = BeautifulSoup(text or "", "lxml")
        title = self._detail_title(soup, cfg)
        source_node = _body_node(soup, cfg) or soup
        # Line breaks survive flattening: "主办单位:X" and "报名费:Y" sharing one
        # line read as a single value, which is the wrong claim this file avoids.
        body = _flatten(source_node)[:_BODY_LIMIT]
        fields: dict[str, str] = {}
        if spec.id == "drivendata" and any(
            node.get_text(strip=True) == "Completed" for node in soup.select("strong")
        ):
            fields["status"] = "Completed"
        published = self._detail_date(soup, cfg)
        if published:
            fields["published"] = published
        apply_url = self._apply_url(soup, url, spec, cfg)
        if apply_url:
            fields["apply_url"] = apply_url
        return Parsed(
            url=url,
            title=title,
            body=body,
            meta=clean(meta_content(soup, "description") or meta_content(soup, "og:description")),
            fields=fields,
            apply_url=apply_url,
        )

    def _detail_title(self, soup: BeautifulSoup, cfg) -> str | None:
        node = soup.select_one(cfg["title_selector"]) if cfg.get("title_selector") else None
        value = text_of(node, limit=300) if node else ""
        if not value and soup.title:
            value = text_of(soup.title, limit=300)
        split = cfg.get("title_split")
        if split and split in value:
            value = value.split(split, 1)[0]
        return clean(value)

    def _detail_date(self, soup: BeautifulSoup, cfg) -> str | None:
        from_meta = meta_content(soup, cfg.get("date_meta")) if cfg.get("date_meta") else ""
        if from_meta:
            return clean(from_meta)
        selector = cfg.get("date_meta_selector")
        if not selector:
            return None
        for node in soup.select(selector):
            value = self._strip_date_prefix(text_of(node, limit=60), cfg)
            if value and _looks_like_date(value):
                return value
        return None

    def _apply_url(self, soup, base_url: str, spec, cfg) -> str | None:
        """The first link whose own text says register/apply, on an approved host."""
        stem = cfg.get("apply_text_pattern", "报名|申请|提交|注册|apply|register")
        pattern = re.compile(stem, re.I)
        for link in soup.select(cfg.get("apply_link_selector", "a[href]")):
            if not pattern.search(link.get_text(" ", strip=True)):
                continue
            resolved = resolve(link.get("href"), base_url, spec)
            if resolved:
                return resolved
        return None


_LOGICAL = {
    "type_selector": "type",
    "status_selector": "status",
    "organizer_selector": "organizer",
    "date_range_selector": "date_range",
    "prize_selector": "prize",
    "deadline_selector": "submission_deadline",
}


def _looks_like_date(value: str) -> bool:
    return bool(re.search(r"(19|20)\d{2}", value))


def _flatten(node) -> str:
    lines = (_WS.sub(" ", chunk).strip() for chunk in node.get_text("\n", strip=True).splitlines())
    return "\n".join(line for line in lines if line)


def _body_node(soup: BeautifulSoup, cfg):
    for selector in filter(None, (cfg.get("body_selector"), "article", "main")):
        node = soup.select_one(selector)
        if node is not None and len(node.get_text(strip=True)) > 80:
            return node
    return soup.select_one("body")


__all__ = ["HtmlAdapter"]
