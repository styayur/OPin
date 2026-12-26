"""Separate a search hint from what was actually observed on a source page."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from functools import cache

from crawler.models.opportunity import Opportunity

LABELS = {
    "deadline_only": "Deadline only · opening unconfirmed",
    "scheduled": "Within listed dates · check availability",
    "upcoming": "Scheduled to open",
    "declared_open": "Source reported open",
    "declared_rolling": "Source reported rolling applications",
    "unknown": "Availability unknown",
    "unavailable": "Notice unavailable · historical dates only",
    "expired": "Deadline passed",
    "ended": "Event ended",
    "closed": "Closed",
    "withdrawn": "Withdrawn",
    "cancelled": "Cancelled",
}

DATE_FIELDS = ("registration_opens_at", "registration_deadline", "submission_deadline")
_ZONE = re.compile(
    r"\b(?:Geneva Time|UTC|GMT|CET|CEST|ET|EST|EDT|PST|PDT|JST|IST)\b"
    r"|北京时间|(?<=\d)[+-]\d\d:\d\d\b|(?<=\d)Z\b"
)


@cache
def _intervals():
    from crawler.sources import load_registry

    return {s.id: s.crawl_interval_hours for s in load_registry().enabled_sources()}


def instant(stamp: str) -> datetime:
    value = datetime.fromisoformat(stamp.removesuffix("Z"))
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _proof(o, field):
    p = o.verification.field_evidence.get(field)
    if p and p.state == "observed" and p.excerpt and not p.conflict and p.method != "carry_forward":
        return p
    return None


def date_context(o, field):
    """Preserve day precision. A registry default is never a quote from a notice."""
    precision = o.date_precision.get(field)
    proof = _proof(o, field)
    zone = _ZONE.search(proof.excerpt) if proof and precision == "datetime" else None
    basis = "stated" if zone else "not_stated"
    if not zone and precision == "datetime" and o.timezone:
        basis = "source_default"
    return {
        "precision": precision,
        "timezone_basis": basis,
        "stated_timezone": zone[0] if zone else None,
    }


def date_note(o, field):
    context = date_context(o, field)
    if context["precision"] == "date":
        return "Date only · time and zone unspecified"
    if context["timezone_basis"] == "source_default":
        return "Time zone assumed from source settings"
    return ""


def listing_declaration(o):
    """Validate the one approved application timetable that publishes a status cell."""
    proof = _proof(o, "listing_status")
    due = _proof(o, "registration_deadline")
    title = _proof(o, "title")
    if not (
        proof
        and title
        and due
        and o.source.source_id == "esa"
        and proof.method == "selector"
        and proof.source_url == title.source_url == due.source_url
        and title.excerpt == o.title
        and f" {o.title} {due.excerpt} " in proof.excerpt
        and proof.excerpt.endswith(" Open")
        and isinstance(o.registration_deadline, datetime)
        and o.date_precision.get("registration_deadline") == "datetime"
        and o.registration_deadline.utcoffset() == timedelta(hours=1)
    ):
        return None
    try:
        deadline = datetime.strptime(due.excerpt, "%d %B %Y, %H:%M CET")
    except ValueError:
        return None
    return proof if deadline == o.registration_deadline.replace(tzinfo=None) else None


def _declaration(o):
    # A status cell from a timetable is distinct from the entry's search status.
    # Keep its original timestamp even if a later refresh checked another field.
    proof = _proof(o, "status")
    if "status" not in o.verification.field_evidence:
        if listing := listing_declaration(o):
            return "declared_open", listing, "Open"
    if not proof:
        return None
    word = proof.excerpt.strip().casefold()
    if word in {"open", "报名中", "可报名", "applications are open", "applications are now open"}:
        return "declared_open", proof, proof.excerpt
    if word in {"常态报名", "长期有效", "长期征集", "滚动申请", "rolling applications", "rolling"}:
        return "declared_rolling", proof, proof.excerpt
    return None


def _basis(o, now, field, declaration):
    if o.status in {"archived", "cancelled"} and _proof(o, "status"):
        return "withdrawn" if o.status == "archived" else "cancelled"
    if o.source.health == "unavailable":
        return "unavailable"
    # Month and year placeholders are private to storage and absent from JSON.
    # A date-only deadline has passed everywhere once UTC-12 has moved on.
    precise = o.date_precision.get(field) in {"date", "datetime"}
    cutoff = getattr(o, field) if precise else None
    if isinstance(cutoff, datetime) and cutoff <= now:
        return "expired"
    if cutoff and not isinstance(cutoff, datetime) and cutoff < (now - timedelta(hours=12)).date():
        return "expired"
    if o.status == "closed":
        if cutoff and not _proof(o, "status"):
            return "unknown"
        return "ended" if o.event_end and not cutoff else "closed"
    if o.status not in {"open", "rolling", "upcoming"} or not o.verification.reviewed_at:
        return "unknown"
    if o.source.last_verified_at != o.verification.reviewed_at:
        return "unknown"
    start = o.registration_opens_at
    if (
        o.status == "upcoming"
        or (isinstance(start, datetime) and start > now)
        or (start and not isinstance(start, datetime) and start > now.date())
    ):
        return "upcoming" if start and _proof(o, "registration_opens_at") else "unknown"
    if declaration:
        label, p, _ = declaration
        if (
            p.observed_at == o.verification.reviewed_at
            and p.observed_at <= now
            and (not o.updated_at or p.observed_at >= o.updated_at)
            and (title := _proof(o, "title"))
            and title.excerpt == o.title
            and all(
                (e := _proof(o, key)) and e.observed_at == p.observed_at
                for key in ("title", *DATE_FIELDS)
                if getattr(o, key)
            )
            and (label, o.status) in {("declared_open", "open"), ("declared_rolling", "rolling")}
        ):
            return label
    if (
        not cutoff
        or not _proof(o, field)
        or o.date_precision.get(field) not in {"date", "datetime"}
    ):
        return "unknown"
    opening = _proof(o, "registration_opens_at")
    if (
        start
        and opening
        and opening.source_url == _proof(o, field).source_url
        and opening.observed_at == _proof(o, field).observed_at
        and o.date_precision.get("registration_opens_at") in {"date", "datetime"}
    ):
        return "scheduled"
    return "deadline_only"


def availability(o: Opportunity, now: datetime) -> dict:
    """Evaluate as of the export, without refreshing a source observation."""
    field = "registration_deadline" if o.registration_deadline else "submission_deadline"
    declaration = _declaration(o)
    basis = _basis(o, now, field, declaration)
    stamp = o.verification.reviewed_at
    hours = _intervals().get(o.source.source_id)
    due = stamp + timedelta(hours=hours) if stamp and hours else None
    fresh = bool(
        due
        and stamp <= now < due
        and o.source.health == "fresh"
        and o.source.last_verified_at == stamp
    )
    return {
        "basis": basis,
        "verified_open": fresh and basis == "declared_open",
        "within_interval": fresh,
        "refresh_due_at": due.isoformat() if due else None,
        "declaration": (
            {
                "text": declaration[2],
                "observed_at": declaration[1].observed_at.isoformat(),
                "url": declaration[1].source_url,
                "applies_to_snapshot": basis == declaration[0] and fresh,
            }
            if declaration
            else None
        ),
        "dates": {k: date_context(o, k) for k in DATE_FIELDS if k in o.date_precision},
    }


def explanation(o, info):
    parts = [LABELS[info["basis"]]]
    if declaration := info["declaration"]:
        parts.append(
            f"Source wording on {declaration['observed_at'][:10]} UTC — {declaration['text']}"
        )
    if not info["within_interval"] and o.status in {"open", "rolling", "upcoming"}:
        parts.append("Recheck at source")
    return ". ".join(parts)
