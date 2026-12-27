"""Same notice, two websites.

University boards and association portals republish each other's calls. The index
keeps one record and lists the other origin as an alternate, because two entries
for one deadline reads as two opportunities.
"""

from __future__ import annotations

from datetime import date, datetime

from crawler.extraction.textnorm import compact, jaccard, normalize_title
from crawler.models.opportunity import Opportunity, SourceRef, value_is_set


def dedup_key(opp: Opportunity) -> str:
    """Coarse bucket for candidate lookup: normalised title with spaces removed."""
    return compact(normalize_title(opp.title))[:64]


def effective_day(opp: Opportunity) -> date | None:
    for value in (opp.submission_deadline, opp.registration_deadline, opp.published_at):
        if value_is_set(value):
            return value.date() if isinstance(value, datetime) else value
    return None


def is_duplicate(new: Opportunity, other: Opportunity) -> bool:
    if new.id == other.id:
        return False
    if new.source.source_id == other.source.source_id:
        return bool(
            new.title_norm == other.title_norm
            and new.submission_deadline
            and new.submission_deadline == other.submission_deadline
            and new.registration_deadline == other.registration_deadline
        )
    if new.status == "cancelled" or other.status == "cancelled":
        return False
    if dedup_key(new) != dedup_key(other):
        return False
    new_day, other_day = effective_day(new), effective_day(other)
    if new_day and other_day and abs((new_day - other_day).days) > 3:
        return False
    return jaccard(new.title, other.title) >= 0.6


def find_existing_duplicate(db, opp: Opportunity) -> Opportunity | None:
    """Find a duplicate. Same-source copies require a matching cutoff."""
    for other in db.iter_opportunities():
        if is_duplicate(opp, other):
            return other
    return None


def merge_alternate(target: Opportunity, donor: Opportunity) -> Opportunity:
    """Attach the second origin, keeping the stronger record's fields intact."""
    payload = target.model_dump(mode="python")
    alternate = SourceRef(
        source_id=donor.source.source_id,
        type=donor.source.type,
        canonical_url=donor.source.canonical_url,
        application_url=donor.source.application_url,
        first_seen_at=donor.source.first_seen_at,
        last_seen_at=donor.source.last_seen_at,
        content_hash=donor.source.content_hash,
        health=donor.source.health,
    )
    seen = {a.canonical_url for a in target.alternates} | {target.source.canonical_url}
    if alternate.canonical_url not in seen and len(payload["alternates"]) < 10:
        payload["alternates"].append(alternate)
    return Opportunity.model_validate(payload)


__all__ = [
    "dedup_key",
    "effective_day",
    "find_existing_duplicate",
    "is_duplicate",
    "merge_alternate",
]
