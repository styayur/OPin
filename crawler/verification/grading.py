"""Source grading and the publication gate.

A grade describes how much of a record the index could actually read, starting
from what the registry said about the source. The gate then answers one
question: may this appear on the public portal? Quarantining is the loud answer;
silently publishing a weak record is not an option here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from crawler.models.opportunity import Opportunity, RiskWarning, value_is_set
from crawler.verification.risks import BLOCKING

_ORDER = ("A", "B", "C", "D")
_DATED = (
    "published_at",
    "registration_deadline",
    "submission_deadline",
    "event_start",
    "event_end",
)


def grade_for(spec_grade: str, opp: Opportunity, warnings: list[RiskWarning]) -> str:
    """Start at the registry's expectation and step down for what is missing."""
    codes = {w.code for w in warnings}
    grade = spec_grade if spec_grade in _ORDER else "C"
    evidenced_dates = sum(
        1
        for key in _DATED
        if value_is_set(getattr(opp, key)) and key in opp.verification.field_evidence
    )
    if "listing_only_record" in codes:
        grade = _downgrade(grade, 1)
    if evidenced_dates == 0:
        grade = _downgrade(grade, 1)
    if "organizer_absent" in codes and not opp.organizers:
        grade = _downgrade(grade, 1)
    if codes & {"conflicting_deadlines", "conflicting_fee_statement"}:
        grade = _downgrade(grade, 2)
    return grade


def _downgrade(grade: str, steps: int) -> str:
    index = _ORDER.index(grade) if grade in _ORDER else len(_ORDER) - 1
    return _ORDER[min(index + steps, len(_ORDER) - 1)]


@dataclass(slots=True)
class GateDecision:
    publishable: bool
    reasons: list[str]

    def as_note(self) -> str:
        return "; ".join(self.reasons) if self.reasons else "all checks passed"


def decide(
    opp: Opportunity, grade: str, warnings: list[RiskWarning], *, today: date
) -> GateDecision:
    """Publishable means a reader can act on the record without being misled."""
    reasons: list[str] = []
    blocked = sorted({w.code for w in warnings if w.code in BLOCKING})
    if blocked:
        reasons.extend(blocked)
    if "deadline_conflict" in opp.verification.field_evidence:
        reasons.append("conflicting_deadlines")
    if "organizer_conflict" in opp.verification.field_evidence:
        reasons.append("conflicting_organizers")
    period = opp.verification.field_evidence.get("event_period")
    if period and period.state == "needs_review":
        reasons.append("uncertain_event_period")
    if grade == "D":
        reasons.append("grade_d_source")
    if opp.source.canonical_url.lower().startswith("http://"):
        reasons.append("insecure_origin")
    if not opp.categories:
        reasons.append("no_category")
    if re.search(
        r"名单|评审结果|评选结果|获奖公告|颁奖典礼|回顾|圆满|公示|"
        r"决赛结果|议程发布|获奖情况|获奖作品展|winners announced|recap",
        opp.title,
        re.I,
    ):
        reasons.append("non_opportunity")
    for field in ("title", "registration_deadline", "submission_deadline", "registration_opens_at"):
        proof = opp.verification.field_evidence.get(field)
        if getattr(opp, field) and not (proof and proof.excerpt):
            reasons.append("missing_proof_" + field)
    if opp.status == "open" and any(
        opp.date_precision.get(field) in {"month", "year"}
        for field in ("registration_deadline", "submission_deadline")
    ):
        reasons.append("coarse_active_date")
    if opp.status == "open" and not (
        opp.registration_deadline
        or opp.submission_deadline
        or "status" in opp.verification.field_evidence
    ):
        reasons.append("unproven_open")
    undated = not value_is_set(opp.submission_deadline) and not value_is_set(
        opp.registration_deadline
    )
    if not reasons and grade == "C" and undated and opp.status not in {"rolling", "cancelled"}:
        # A C-grade record nobody can time is a news item, not an opportunity.
        reasons.append("unactionable_c_grade")
    return GateDecision(publishable=not reasons, reasons=reasons)


__all__ = ["GateDecision", "decide", "grade_for"]
