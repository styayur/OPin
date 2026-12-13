"""Verification: what a record may be published as, and whether it may be published."""

from crawler.verification.dedup import (
    dedup_key,
    effective_day,
    find_existing_duplicate,
    is_duplicate,
    merge_alternate,
)
from crawler.verification.grading import GateDecision, decide, grade_for
from crawler.verification.risks import BLOCKING, blocking, body_is_readable, detect_risks  # noqa: F401

__all__ = [
    "BLOCKING",
    "GateDecision",
    "blocking",
    "body_is_readable",
    "decide",
    "dedup_key",
    "effective_day",
    "find_existing_duplicate",
    "grade_for",
    "is_duplicate",
    "merge_alternate",
]
