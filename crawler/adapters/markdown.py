"""Markdown sources: the MLH season page and its per-event detail documents.

A site that publishes Markdown for machines deserves better than HTML scraping,
and this adapter takes the offer literally — table rows and ``- **Key:** value``
lines, with no dependency on how the same content renders in a browser.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from crawler.adapters.base import Entry, Parsed, clean, resolve
from crawler.models.source import SourceSpec

_ROW = re.compile(r"^\|(.*?)\|\s*$")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_KEY_LINE = re.compile(r"^\s*[-*]\s*\*\*\s*([^:]+?)\s*:\s*\*\*\s*(.*)$")
_HEADING = re.compile(r"^#\s+(.+)$")
_SECTION = re.compile(r"^##\s+(.+?)\s*$")
_WS = re.compile(r"\s+")
_BODY_LIMIT = 40_000
_HEADING_MARK = re.compile(r"^#{1,6}\s*")
_BULLET = re.compile(r"^[-*+]\s+")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_EM = re.compile(r"\*(?!\s)([^*]+?)\*")
_CODE = re.compile(r"`([^`]*)`")
_TABLE_MARK = re.compile(r"^\||^\s*:?-{3,}")


class MarkdownTableAdapter:
    name = "md_table"

    def entries(self, spec: SourceSpec, text: str, base_url: str) -> list[Entry]:
        cfg = spec.adapter_config
        wanted = {s.lower() for s in cfg.get("table_sections", [])}
        columns = cfg.get("columns") or []
        section = ""
        out: list[Entry] = []
        seen: set[str] = set()
        for raw in (text or "").splitlines():
            heading = _SECTION.match(raw)
            if heading:
                section = heading.group(1).lower()
                continue
            row = _ROW.match(raw.strip())
            if not row or set(row.group(1)) <= {"-", " ", ":"}:
                continue
            cells = [c.strip() for c in row.group(1).split("|")]
            link = _LINK.search(cells[0] if cells else "")
            if not link:
                continue
            url = resolve(link.group(2), base_url, spec)
            if not url or url in seen:
                continue
            suffix = cfg.get("detail_md_suffix")
            if suffix and not urlsplit(url).path.endswith(suffix):
                continue
            fields = _zip(columns, cells)
            entry = Entry(
                url=url,
                title=clean(link.group(1)) or "",
                published=fields.get("published"),
                fields=_shape(fields, cfg),
                listing_url=base_url,
            )
            if not entry.title:
                continue
            if wanted and section and section not in wanted:
                continue
            seen.add(url)
            out.append(entry)
            if len(out) >= int(cfg.get("max_rows", 40)):
                break
        return out

    def detail(self, spec: SourceSpec, text: str, url: str) -> Parsed:
        cfg = spec.adapter_config
        if looks_html(text):
            # The publisher sent an HTML page where it advertises Markdown. Reading it
            # as Markdown would put a doctype in the summary, so say there is no body.
            return Parsed(url=url, body="", fields={})
        body = prose(text)[:_BODY_LIMIT]
        title = ""
        fields: dict[str, str] = {}
        links: list[tuple[str, str]] = []
        in_links = False
        for raw in (text or "").splitlines():
            if not title:
                heading = _HEADING.match(raw.strip())
                if heading:
                    title = clean(heading.group(1)) or ""
            if _SECTION.match(raw.strip()):
                in_links = _SECTION.match(raw.strip()).group(1).lower() in {
                    "links",
                    "registration",
                }
                continue
            key_line = _KEY_LINE.match(raw)
            if key_line:
                fields[key_line.group(1).strip().lower()] = clean(key_line.group(2)) or ""
            elif in_links:
                link = _LINK.search(raw)
                if link:
                    links.append((link.group(1).strip(), link.group(2).strip()))

        shaped = _shape(fields, cfg)
        apply_url = None
        for _label, target in links:
            resolved = resolve(target, url, spec) or (
                target if target.lower().startswith("https://") else None
            )
            if resolved:
                shaped["apply_url"] = resolved
                apply_url = resolved
                break
        return Parsed(
            url=url,
            title=title or None,
            body=body,
            meta=None,
            fields=shaped,
            apply_url=apply_url,
        )


def looks_html(text: str) -> bool:
    head = (text or "")[:400].lstrip().lower()
    return head.startswith(("<!doctype html", "<html")) or head.startswith("<")


def prose(text: str) -> str:
    """Turn the document into readable text.

    Table rows are listing furniture, not prose, and are dropped; the Markdown
    marks around a heading or a key are stripped so a summary reads as sentences.
    """
    out: list[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or _TABLE_MARK.match(line) or set(line) <= {"-", " ", ":"}:
            continue
        line = _HEADING_MARK.sub("", line)
        line = _BULLET.sub("", line)
        line = _LINK.sub(lambda m: f"{m.group(1)} {m.group(2)}", line)
        line = _BOLD.sub(r"\1", line)
        line = _CODE.sub(r"\1", line)
        line = _EM.sub(r"\1", line)
        line = _WS.sub(" ", line).strip()
        if line:
            out.append(line)
    return " ".join(out)


def _zip(columns: list[str], cells: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for index, name in enumerate(columns):
        if index < len(cells) and cells[index]:
            out[name.strip().lower()] = cells[index]
    return out


# Listing columns and detail keys use different words for the same idea.
_ALIASES = {
    "dates": "date_range",
    "date": "date_range",
    "deadline": "submission_deadline",
    "prizes": "prize",
    "prize pool": "prize",
    "location": "location",
    "format": "format",
    "status": "status",
    "organizer": "organizer",
    "host": "organizer",
}


def _shape(fields: dict[str, str], cfg: SourceSpec | dict) -> dict[str, str]:
    config = cfg if isinstance(cfg, dict) else getattr(cfg, "adapter_config", {})
    extra = config.get("field_aliases") or {}
    out: dict[str, str] = {}
    for key, value in fields.items():
        if not value:
            continue
        logical = _ALIASES.get(key.strip().lower()) or extra.get(key.strip().lower()) or key
        out[logical] = value
    return out


__all__ = ["MarkdownTableAdapter", "looks_html", "prose"]
