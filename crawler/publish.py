"""Open formats: the same validated records as JSON, RSS and ICS.

Everything here is a projection of the canonical record — no field is computed a
second way, so a subscriber and a portal reader cannot be shown different dates.
Writes go through a temporary file and a rename, because a half-written feed is
worse than yesterday's feed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from crawler.availability import availability, date_note, explanation, instant
from crawler.brand import BRAND
from crawler.models.opportunity import Opportunity
from crawler.storage.db import canonical_json, effective_deadline

FEED_LIMIT = 200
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


# These are editorial notes. Only the short locator is quoted from the source.
# Bind both raw inputs so that changed criteria require a new review.
_CIE = {
    "cie-f35833a718634b53": (
        "e0796a16d038d698fec0ffa032dddb96bf2e805d9d771b1c3f9d2078f17a654a",
        "10cdf80ba0e167f7317aa2cddabb96a372cdadb4833407a1cd850395dadab447",
        "资格摘要：高级会员满三年（入会级别截止日见原文），须符合诚信纪律要求，"
        "并有突出的电子信息研究成果或技术产业贡献。两院院士可免会龄与级别要求。",
        "2023年12月31日",
    ),
    "cie-b54ffff576d5d866": (
        "4bf5ba3781371ba2236e430d616ea0b8057fae75c4059f3c45a2dfa9333cdc1e",
        "e218312b191256ac919820f77dc96ac14749999e308c939607b1b1faf4b549b5",
        "资格摘要：面向科研和学术影响力较强的国内高校、科研机构或骨干企业。"
        "须有办会经验，并能为论坛提供人员及相关保障。",
        "承办单位资质",
    ),
}


def project_eligibility(item: Opportunity) -> None:
    if item.source.source_id != "cie" or item.id not in _CIE:
        return
    evidence = item.verification.field_evidence.get("eligibility")
    if not evidence or not evidence.excerpt or not item.eligibility.note:
        raise ValueError("CIE eligibility requires review")
    note_hash, excerpt_hash, summary, locator = _CIE[item.id]
    if (item.eligibility.note, evidence.excerpt) == (summary, locator):
        return
    if (
        hashlib.sha256(item.eligibility.note.encode()).hexdigest() != note_hash
        or hashlib.sha256(evidence.excerpt.encode()).hexdigest() != excerpt_hash
        or locator not in evidence.excerpt
    ):
        raise ValueError("CIE criteria changed")
    item.eligibility.note = summary
    evidence.excerpt = locator


def portal_record(original: Opportunity) -> Opportunity:
    """Project a private observation for the portal without rewriting its evidence."""
    item = original.model_copy(deep=True)
    project_eligibility(item)
    fields = item.verification.field_evidence
    # A generated summary must not be presented as a quote or attributed to the publisher.
    fields.pop("summary", None)
    fields.pop("copyright_terms", None)
    item.copyright_terms = None
    for key in ("categories", "entry_fee", "prize"):
        if key in fields:
            fields[key].excerpt = None
    facts = [item.source.source_id, ", ".join(c.replace("_", " ") for c in item.categories)]
    for key in ("registration_deadline", "submission_deadline"):
        value = getattr(item, key)
        if value and item.date_precision.get(key) in {"date", "datetime"}:
            facts.append(f"{key.replace('_', ' ')} {value.isoformat()[:10]}")
    item.summary = " · ".join(facts) + ". Check eligibility and rights at the original source."
    return item


def public_dict(opp: Opportunity) -> dict[str, Any]:
    """The record exactly as stored, so a consumer can diff it against the index."""
    item = json.loads(canonical_json(opp))
    for key, precision in opp.date_precision.items():
        if precision in {"month", "year"} and item.get(key):
            item[key] = None
    return item


def build_dataset(records: list[Opportunity], *, generated_at: str, counts: dict[str, Any]) -> str:
    now = instant(generated_at)
    payload = {
        "dataset": BRAND.short_name.lower(),
        "schema_version": 1,
        "dataset_version": generated_at,
        "software_version": BRAND.version,
        "generated_at": generated_at,
        # Rights vary by notice. The software grant does not cover quotations.
        "license": "NOASSERTION",
        "attribution": attribution(),
        "counts": counts,
        "status_semantics": (
            "items.status is a search filter. See quality[id].availability for the evidence "
            "at generated_at. items.timezone is a source setting. Only "
            "dates[field].stated_timezone records a time zone from the notice."
        ),
        "coarse_dates": {
            o.id: {
                k: getattr(o, k).isoformat()[: 4 if p == "year" else 7]
                for k, p in o.date_precision.items()
                if p in {"month", "year"} and getattr(o, k)
            }
            for o in records
            if {"month", "year"} & set(o.date_precision.values())
        },
        "quality": {
            o.id: {
                "last_verified": o.verification.reviewed_at.isoformat().replace("+00:00", "Z")
                if o.verification.reviewed_at
                else None,
                "evidenced_fields": len(o.verification.field_evidence),
                "availability": availability(o, now),
                "risk_codes": [w.code for w in o.verification.warnings],
            }
            for o in records
        },
        "items": [public_dict(o) for o in records],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def build_rss(records: list[Opportunity], *, site_url: str, generated_at: str) -> str:
    """RSS 2.0 over the newest publishable records. No HTML from the source is embedded."""
    items = []
    now = instant(generated_at)

    def published(o):
        return (
            _instant(o.published_at)
            if o.date_precision.get("published_at") in {"date", "datetime"}
            else None
        ) or o.source.first_seen_at

    for opp in sorted(
        records,
        key=lambda o: (published(o) or datetime.min.replace(tzinfo=UTC), o.id),
        reverse=True,
    )[:FEED_LIMIT]:
        day = published(opp)
        link = _rss_link(opp, site_url)
        updated = opp.updated_at.isoformat() if opp.updated_at else ""
        info = availability(opp, now)
        notes = [explanation(opp, info)]
        notes.extend(dict.fromkeys(date_note(opp, k) for k in info["dates"] if date_note(opp, k)))
        if opp.summary:
            notes.append(opp.summary)
        parts = [
            "    <item>",
            f"      <title>{xml_text(opp.title)}</title>",
            f"      <link>{link}</link>",
            f'      <guid isPermaLink="false">{xml_text(opp.id)}</guid>',
            f"      <description>{xml_text('. '.join(notes))}</description>",
            f"      <opind:sourceId>{xml_text(opp.source.source_id)}</opind:sourceId>",
            f"      <opind:canonicalUrl>{xml_text(opp.source.canonical_url)}</opind:canonicalUrl>",
            f"      <opind:grade>{xml_text(opp.verification.source_grade)}</opind:grade>",
            f"      <opind:updated>{xml_text(updated)}</opind:updated>",
            f"      <opind:status>{xml_text(opp.status)}</opind:status>",
            f"      <opind:availability>{info['basis']}</opind:availability>",
            f"      <opind:verifiedOpen>{str(info['verified_open']).lower()}</opind:verifiedOpen>",
        ]
        if day is not None:
            parts.append(
                f"      <pubDate>{day.astimezone(UTC):%a, %d %b %Y %H:%M:%S} GMT</pubDate>"
            )
        for category in opp.categories:
            parts.append(f"      <category>{xml_text(category)}</category>")
        parts.append("    </item>")

        for kind, field in _KIND_TO_FIELD.items():
            if opp.date_precision.get(field) in {"datetime", "date"} and getattr(opp, field):
                stamp = getattr(opp, field).isoformat()
                parts.insert(-1, f"      <opind:{kind}>{stamp}</opind:{kind}>")
                zone = info["dates"][field]["timezone_basis"]
                parts.insert(-1, f"      <opind:{kind}ZoneBasis>{zone}</opind:{kind}ZoneBasis>")
        items.append("\n".join(parts))
    body = "\n".join(items)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:opind="https://opendata.org/schemas/opindex/1">\n'
        "  <channel>\n"
        f"    <title>{xml_text(BRAND.product_name)}</title>\n"
        f"    <link>{xml_text(site_url.rstrip('/'))}/</link>\n"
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
    """Export exact deadlines in UTC or as local all-day events."""
    now = instant(generated_at)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{BRAND.product_name}//{BRAND.short_name.lower()}//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + _fold(BRAND.product_name + " deadlines"),
        "X-WR-TIMEZONE:UTC",
    ]
    from crawler.legacy import EVENTS

    for opp in records:
        info = availability(opp, now)
        legacy = EVENTS.get(opp.id)
        if legacy and opp.date_precision.get("submission_deadline") not in {"date", "datetime"}:
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{opp.id}@openopportunityindex",
                    "DTSTAMP:20261218T080000Z",
                    "SEQUENCE:1797580800",
                    f"DTSTART;VALUE=DATE:{legacy}",
                    "STATUS:CANCELLED",
                    "SUMMARY:Withdrawn deadline",
                    "END:VEVENT",
                ]
            )
        for kind, field in _KIND_TO_FIELD.items():
            value = getattr(opp, field)
            precision = opp.date_precision.get(field)
            if value is None or precision not in {"date", "datetime"}:
                continue
            # Evidence and expiry can change even if the original item did not.
            stamp = max(opp.updated_at or now, now)
            if isinstance(value, datetime):
                timing = [f"DTSTART:{value.astimezone(UTC):%Y%m%dT%H%M%SZ}"]
            else:
                timing = [
                    f"DTSTART;VALUE=DATE:{value:%Y%m%d}",
                    f"DTEND;VALUE=DATE:{value + timedelta(days=1):%Y%m%d}",
                ]
            suffix = "-registration" if kind == "registration" else ""
            # Retract the reminder, not the underlying opportunity, when an
            # unverified historical page is no longer available.
            unavailable = info["basis"] == "unavailable"
            summary = "Unverified reminder removed" if unavailable else _deadline_label(kind)
            remark = explanation(opp, info)
            if note := date_note(opp, field):
                remark += ". " + note
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{opp.id}{suffix}@"
                    + (
                        "openopportunityindex"
                        if legacy and not suffix
                        else BRAND.short_name.lower()
                    ),
                    f"DTSTAMP:{stamp.astimezone(UTC):%Y%m%dT%H%M%SZ}",
                    f"SEQUENCE:{int(stamp.timestamp())}",
                    "STATUS:CANCELLED"
                    if unavailable or opp.status in {"cancelled", "archived"}
                    else "STATUS:TENTATIVE"
                    if info["basis"] in {"deadline_only", "unknown", "scheduled", "upcoming"}
                    or not info["within_interval"]
                    else "STATUS:CONFIRMED",
                    "X-OPIN-AVAILABILITY:" + info["basis"],
                    "X-OPIN-ZONE-BASIS:" + info["dates"][field]["timezone_basis"],
                    *timing,
                    "SUMMARY:" + _fold(summary + " — " + opp.title),
                    "DESCRIPTION:" + _fold(remark + ". " + _ics_description(opp, precision)),
                    "URL:" + opp.source.canonical_url,
                    "TRANSP:TRANSPARENT",
                    "END:VEVENT",
                ]
            )
    lines.append("END:VCALENDAR")
    return "\r\n".join(_wrap(line) for line in lines) + "\r\n"


def _wrap(line: str) -> str:
    parts = [""]
    size = 0
    for char in line:
        width = len(char.encode())
        if size + width > 75:
            tail = len(parts[-1]) - len(parts[-1].rstrip(" "))
            if tail and tail < 70:
                parts[-1] = parts[-1][:-tail]
            else:
                tail = 0
            parts.append(" " * (1 + tail))
            size = 1 + tail
        parts[-1] += char
        size += width
    return "\r\n".join(parts)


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
    return cleaned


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
        "dataset_version": generated_at,
        "software_version": BRAND.version,
        "generated_at": generated_at,
        "last_run": run,
        "counts": counts,
        "sources": sources,
        "known_limits": warnings,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def write_atomic(path: Path, content: str) -> Path:
    """Write beside the target, then rename. A crash leaves the previous file intact."""
    if path.is_file() and path.read_bytes() == content.encode("utf-8"):
        return path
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
