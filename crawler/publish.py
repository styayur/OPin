"""Open formats: the same validated records as JSON, RSS and ICS.

Everything here is a projection of the canonical record — no field is computed a
second way, so a subscriber and a portal reader cannot be shown different dates.
Writes go through a temporary file and a rename, because a half-written feed is
worse than yesterday's feed.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from crawler.brand import BRAND
from crawler.models.opportunity import Opportunity
from crawler.storage.db import canonical_json, effective_deadline

FEED_LIMIT = 200
ICS_STAMP = "20260101T000000Z"
_XML_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"}


def xml_text(value: str | None) -> str:
    """Escape for an XML text node. Fetched pages are never inserted unescaped."""
    if not value:
        return ""
    return "".join(_XML_ESCAPES.get(ch, ch) for ch in value)


def _instant(value: datetime | date | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime(value.year, value.month, value.day, 12, 0, tzinfo=UTC)


def _date_only(value: datetime | date | None) -> date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def attribution(brand: Any = BRAND) -> str:
    return f"{brand.product_name} v{brand.version} — {brand.repo_url}"


def public_dict(opp: Opportunity) -> dict[str, Any]:
    """The record exactly as stored, so a consumer can diff it against the index."""
    return json.loads(canonical_json(opp))


def build_dataset(records: list[Opportunity], *, generated_at: str, counts: dict[str, Any]) -> str:
    payload = {
        "dataset": BRAND.short_name.lower(),
        "schema_version": 1,
        "generated_at": generated_at,
        "license": BRAND.license_id,
        "attribution": attribution(),
        "counts": counts,
        "items": [public_dict(o) for o in records],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def build_rss(records: list[Opportunity], *, site_url: str, generated_at: str) -> str:
    """RSS 2.0 over the newest publishable records. No HTML from the source is embedded."""
    items = []
    for opp in records[:FEED_LIMIT]:
        deadline, _kind = effective_deadline(opp)
        day = _instant(deadline) or _instant(opp.published_at)
        link = _rss_link(opp, site_url)
        parts = [
            "    <item>",
            f"      <title>{xml_text(opp.title)}</title>",
            f"      <link>{link}</link>",
            f'      <guid isPermaLink="false">{xml_text(opp.id)}</guid>',
            f"      <description>{xml_text(opp.summary or '')}</description>",
            f"      <opind:sourceId>{xml_text(opp.source.source_id)}</opind:sourceId>",
            f"      <opind:canonicalUrl>{xml_text(opp.source.canonical_url)}</opind:canonicalUrl>",
            f"      <opind:grade>{xml_text(opp.verification.source_grade)}</opind:grade>",
            f"      <opind:status>{xml_text(opp.status)}</opind:status>",
        ]
        if day is not None:
            parts.append(
                f"      <pubDate>{day.astimezone(UTC):%a, %d %b %Y %H:%M:%S} GMT</pubDate>"
            )
        for category in opp.categories:
            parts.append(f"      <category>{xml_text(category)}</category>")
        parts.append("    </item>")
        items.append("\n".join(parts))

    body = "\n".join(items)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:opind="https://opendata.org/schemas/opindex/1">\n'
        "  <channel>\n"
        f"    <title>{xml_text(BRAND.product_name)}</title>\n"
        f"    <link>{site_url.rstrip('/')}/</link>\n"
        f"    <description>{xml_text(BRAND.tagline)}</description>\n"
        "    <language>zh-CN,en</language>\n"
        f"    <lastBuildDate>{_rfc822(generated_at)}</lastBuildDate>\n"
        f"{body}\n"
        "  </channel>\n"
        "</rss>\n"
    )


def _rss_link(opp: Opportunity, site_url: str) -> str:
    from crawler.security.urls import is_clickable

    page = f"{site_url.rstrip('/')}/opportunity/{opp.id}/"
    return xml_text(page if is_clickable(page) else opp.source.canonical_url)


def _rfc822(stamp: str) -> str:
    try:
        moment = datetime.fromisoformat(stamp)
    except ValueError:
        return stamp
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return f"{moment.astimezone(UTC):%a, %d %b %Y %H:%M:%S} GMT"


def build_ics(records: list[Opportunity], *, generated_at: str) -> str:
    """Deadlines as all-day events. Records without a stated date are left out.

    The UID is the record id, so re-publishing an event updates it in the
    subscriber's calendar instead of stacking duplicates.
    """
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{BRAND.product_name}//{BRAND.short_name.lower()}//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + _fold(BRAND.product_name + " deadlines"),
        "X-WR-TIMEZONE:UTC",
    ]
    added = 0
    for opp in records:
        deadline, kind = effective_deadline(opp)
        day = _date_only(deadline)
        if day is None:
            continue
        precision = opp.date_precision.get(_KIND_TO_FIELD.get(kind or "", ""), "date")
        summary = f"{_deadline_label(kind)} — {opp.title}"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{opp.id}@{BRAND.short_name.lower()}",
                f"DTSTAMP:{ICS_STAMP}",
                f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
                f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                f"SUMMARY:{_fold(summary)}",
                f"DESCRIPTION:{_fold(_ics_description(opp, precision))}",
                f"URL:{_fold(opp.source.canonical_url)}",
                "TRANSP:TRANSPARENT",
                "END:VEVENT",
            ]
        )
        added += 1
    lines.append("END:VCALENDAR")
    out = "\r\n".join(lines) + "\r\n"
    return out


def _ics_description(opp: Opportunity, precision: str) -> str:
    fee = opp.entry_fee.status
    note = f"Source grade {opp.verification.source_grade}; fee stated as {fee}."
    if precision in {"month", "year", "unknown"}:
        note += " The source states this date only coarsely."
    return f"{opp.source.canonical_url} {note}"


_KIND_TO_FIELD = {"submission": "submission_deadline", "registration": "registration_deadline"}


def _deadline_label(kind: str | None) -> str:
    return {
        "registration": "Registration closes",
        "submission": "Submissions close",
    }.get(kind or "", "Date")


def _fold(text: str) -> str:
    """RFC 5545 line folding, with commas and semicolons escaped."""
    cleaned = re.sub(r"[\r\n]+", " ", text or "")
    cleaned = cleaned.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    encoded = cleaned.encode("utf-8")
    chunks = [encoded[i : i + 72].decode("utf-8", "ignore") for i in range(0, len(encoded), 72)]
    return "\r\n ".join(chunks) if chunks else ""


def build_status(
    *,
    generated_at: str,
    run: dict[str, Any],
    counts: dict[str, Any],
    sources: list[dict[str, Any]],
    warnings: list[str],
) -> str:
    payload = {
        "dataset": BRAND.short_name.lower(),
        "schema_version": 1,
        "generated_at": generated_at,
        "last_run": run,
        "counts": counts,
        "sources": sources,
        "known_limits": warnings,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def write_atomic(path: Path, content: str) -> Path:
    """Write beside the target, then rename. A crash leaves the previous file intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    return path


def order_for_feed(records: list[Opportunity], *, today: date) -> list[Opportunity]:
    """Live deadlines first, then everything else by the date the notice carries."""

    def sort_key(opp: Opportunity) -> tuple[int, int, str]:
        deadline = _date_only(effective_deadline(opp)[0])
        if deadline is None:
            return (2, 0, opp.id)
        return ((0 if deadline >= today else 1), abs((deadline - today).days), opp.id)

    return sorted(records, key=sort_key)


__all__ = [
    "FEED_LIMIT",
    "build_dataset",
    "build_ics",
    "build_rss",
    "build_status",
    "order_for_feed",
    "public_dict",
    "write_atomic",
    "xml_text",
]
