"""Separate a search hint from what was actually observed on a source page."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from functools import cache

from crawler.config import SOURCES_DIR
from crawler.models.opportunity import Opportunity
from crawler.record import stable_id
from crawler.security.urls import normalize_url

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
    r"|北京时间|(?<=\d)[+-](?:[01]\d|2[0-3]):?[0-5]\d(?!\d)|(?<=\d)Z\b"
)
LISTING_FIELDS = ("listing_period", "listing_kind", "listing_state")


@cache
def reviewed_listing():
    """The independent direct receipt predates separate status-cell capture."""
    return json.loads((SOURCES_DIR / "esa-observation.json").read_bytes())


def reviewed_cells(target):
    for entry in reviewed_listing()["entries"]:
        if normalize_url(entry["target"]) == target:
            return entry["cells"]
    return None


@cache
def _intervals():
    from crawler.sources import load_registry

    return {s.id: s.crawl_interval_hours for s in load_registry().enabled_sources()}


def instant(stamp: str) -> datetime:
    value = datetime.fromisoformat(stamp.removesuffix("Z"))
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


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
        return "Indexed by date only. Check the notice for the time and time zone."
    if context["timezone_basis"] == "source_default":
        return "Time zone assumed from source settings"
    return ""


def cutoff_field(o):
    # A coarse registration deadline is still the first gate even when a
    # JSON round trip removes its private placeholder date.
    if o.registration_deadline or o.date_precision.get("registration_deadline") in {
        "month",
        "year",
    }:
        return "registration_deadline"
    return "submission_deadline"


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
        and stable_id(o.source.source_id, o.source.canonical_url) == o.id
        and proof.method == "selector"
        and proof.source_url
        == title.source_url
        == due.source_url
        == reviewed_listing()["source_url"]
        and re.fullmatch(
            r"https://education\.esa\.int/apply-for-[a-z0-9-]+", o.source.canonical_url
        )
        and title.excerpt == o.title
        and isinstance(o.registration_deadline, datetime)
        and o.date_precision.get("registration_deadline") == "datetime"
        and o.registration_deadline.utcoffset() == timedelta(hours=1)
    ):
        return None
    expected = reviewed_cells(o.source.canonical_url)
    if any(k in o.verification.field_evidence for k in LISTING_FIELDS):
        # Live observations retain the original boundaries. Check all five
        # cells, the actual status link and the observation instant together.
        columns = (
            "listing_period",
            "title",
            "registration_deadline",
            "listing_kind",
            "listing_state",
        )
        cells = []
        for field in columns:
            part = _proof(o, field)
            if (
                not part
                or part.observed_at != proof.observed_at
                or part.source_url != proof.source_url
                or (field in LISTING_FIELDS and part.method != "selector")
            ):
                return None
            cells.append(part.excerpt)
        if expected and cells != expected:
            return None
    else:
        # A flattened excerpt is ambiguous without the independently captured
        # row. Never use its words or timestamp for a later observation.
        if not expected or proof.observed_at != instant(reviewed_listing()["observed_at"]):
            return None
        cells = expected
    if (
        cells[1] != o.title
        or cells[2] != due.excerpt
        or cells[4] != "Open"
        or proof.excerpt != " ".join(cells)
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
    if (
        normalize_url(proof.source_url) != o.source.canonical_url
        or stable_id(o.source.source_id, o.source.canonical_url) != o.id
    ):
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
    if o.date_precision.get("registration_opens_at") in {"month", "year"}:
        return "unknown"
    start = o.registration_opens_at
    if o.status == "upcoming" and not start:
        return "unknown"
    if (isinstance(start, datetime) and start > now) or (
        start and not isinstance(start, datetime) and start > now.date()
    ):
        return "upcoming" if start and _proof(o, "registration_opens_at") else "unknown"
    if declaration:
        label, p, _ = declaration
        if (
            p.observed_at == o.verification.reviewed_at == o.source.last_seen_at
            and p.observed_at <= now
            and (not o.updated_at or p.observed_at >= o.updated_at)
            and (title := _proof(o, "title"))
            and title.excerpt == o.title
            and all(
                (e := _proof(o, key))
                and e.observed_at == p.observed_at
                and normalize_url(e.source_url) == normalize_url(p.source_url)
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
    now = now.astimezone(UTC)
    field = cutoff_field(o)
    declaration = _declaration(o)
    basis = _basis(o, now, field, declaration)
    stamp = o.verification.reviewed_at
    hours = _intervals().get(o.source.source_id)
    due = stamp + timedelta(hours=hours) if stamp and hours else None
    fresh = bool(
        due
        and stamp <= now < due
        and o.source.health == "fresh"
        and o.source.last_verified_at == stamp == o.source.last_seen_at
    )
    return {
        "basis": basis,
        "verified_open": fresh and basis == "declared_open",
        "within_interval": fresh,
        "refresh_due_at": due.isoformat() if due else None,
        "declaration": (
            {
                "text": declaration[2],
                "observed_at": declaration[1].observed_at.astimezone(UTC).isoformat(),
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
