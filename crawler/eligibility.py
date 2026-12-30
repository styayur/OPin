"""Cognition v1. Evaluate an evidence-bound rule tree without inferring missing facts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from crawler.nexus import Profile, fold, moment

Number = int | float
Group = Literal["all", "any", "not", "if", "waiver"]
Leaf = Literal["in", "range", "unknown", "unrestricted"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    op: Group | Leaf
    args: list[Rule] = Field(default_factory=list, max_length=32)
    field: str = ""
    evidence: str = Field(default="", max_length=1000)
    values: list[str] = Field(default_factory=list, max_length=128)
    min: Number | str | None = None
    max: Number | str | None = None
    as_of: str = ""
    observed: str = ""
    expires: str = ""
    conflict: bool = False

    @model_validator(mode="after")
    def validate_expression(self):
        if self.op in {"all", "any", "not", "if", "waiver"}:
            size = {"not": 1, "if": 2, "waiver": 2}.get(self.op)
            if not self.args or (size and len(self.args) != size):
                raise ValueError("Wrong operand count")
            if self.model_fields_set - {"op", "args"}:
                raise ValueError("Put evidence on individual requirements")
            return self
        if self.field not in Profile.model_fields or "args" in self.model_fields_set:
            raise ValueError("Unknown profile field or unexpected operands")
        if (self.op == "in") != bool(self.values) or any(not v.strip() for v in self.values):
            raise ValueError("Use a nonempty set with in")
        limits = [n for n in (self.min, self.max) if n is not None]
        if (self.op == "range") != bool(limits):
            raise ValueError("Expected inclusive interval")
        for n in limits:
            if self.field in {"project_start", "project_end", "birth_date"}:
                if not isinstance(n, str) or date.fromisoformat(n).isoformat() != n:
                    raise ValueError("Use ISO dates")
            elif isinstance(n, str) or self.field not in NUMERIC:
                raise ValueError("Expected a numeric interval")
        if len(limits) == 2 and self.min > self.max:
            raise ValueError("Inverted interval")
        if self.as_of and (
            self.op != "range"
            or self.field != "age"
            or date.fromisoformat(self.as_of).isoformat() != self.as_of
        ):
            raise ValueError("Age reference must be an ISO date")
        if any(x and moment(x).tzinfo is None for x in [self.observed, self.expires]):
            raise ValueError("Missing time zone")
        return self


NUMERIC = {
    "age",
    "study_year",
    "graduation_year",
    "admission_year",
    "ielts",
    "toefl",
    "work_years",
    "gpa",
    "gpa_scale",
    "partners",
    "team_size",
    "rank_percent",
    "semesters",
    "membership_years",
    "ielts_component",
}
TRUE, FALSE, UNKNOWN, CONFLICT, NA = "TRUE", "FALSE", "UNKNOWN", "CONFLICT", "NOT_APPLICABLE"


def combine(op, states):
    """NA is a skipped branch, never a successful alternative."""
    if op == "not":
        return {TRUE: FALSE, FALSE: TRUE}.get(states[0], states[0])
    if op == "if":
        return {TRUE: states[1], FALSE: NA}.get(states[0], states[0])
    disjunction = op in {"any", "waiver"}
    order = (TRUE, CONFLICT, UNKNOWN, FALSE) if disjunction else (FALSE, CONFLICT, UNKNOWN, TRUE)
    return next((s for s in order if s in states), NA)


def leaf(row, test, profile, now):
    field = test.field
    if row.conflicts or test.conflict:
        return CONFLICT, "conflict"
    if row.status == "unavailable":
        return UNKNOWN, "unavailable"
    if not test.evidence.strip():
        return UNKNOWN, "missing_evidence"
    if (
        not row.observed
        or not row.expires
        or not moment(row.observed) <= now < moment(row.expires)
        or (test.observed and now < moment(test.observed))
        or (test.expires and now >= moment(test.expires))
    ):
        return UNKNOWN, "expired"
    if test.op == "unknown":
        return UNKNOWN, "extraction_failed"
    if test.op == "unrestricted":
        return TRUE, "unrestricted"
    value = profile.get("birth_date" if test.as_of else field)
    if value is None or value == "":
        return UNKNOWN, "no_profile"
    if test.as_of:
        start, end = date.fromisoformat(value), date.fromisoformat(test.as_of)
        if start > end:
            return UNKNOWN, "no_profile"
        value = end.year - start.year - ((end.month, end.day) < (start.month, start.day))
    if test.op == "range":
        ok = (test.min is None or value >= test.min) and (test.max is None or value <= test.max)
    else:
        provided = (
            str(value).split(",")
            if field in {"language", "nationality", "discipline"}
            else [str(value)]
        )
        ok = bool({fold(s) for s in provided}.intersection(fold(s) for s in test.values))
    return (TRUE, "match") if ok else (FALSE, "mismatch")


def decide(row, semantic, profile, now: datetime):
    """Return a scoped conclusion plus the proof trace. Never publish a profile."""
    if now.tzinfo is None:
        raise ValueError("Use an instant with offset")
    profile = Profile.model_validate(profile).model_dump(mode="json", exclude_defaults=True)
    trace = []
    partial = False
    missing, review = set(), set()

    def visit(rule, path="required", role="required", depth=0):
        if depth > 16:
            raise ValueError("Rule nesting limit exceeded")
        if not rule.args:
            field = "birth_date" if rule.as_of else rule.field
            state, reason = leaf(row, rule, profile, now)
            trace.append(
                dict(
                    field=rule.field,
                    state=state,
                    reason=reason,
                    evidence=rule.evidence,
                    input_field=field,
                    provided=field in profile,
                    role=role,
                    path=path,
                    locator=path + ".evidence",
                )
            )
            return (
                state,
                {field} if reason == "no_profile" else set(),
                ({rule.field} if state in {UNKNOWN, CONFLICT} else set()),
                state == TRUE,
            )
        states, gaps, checks = [], set(), set()
        progress = False
        for i, child in enumerate(rule.args):
            label = {"not": "exclusion", "any": "alternative"}.get(rule.op, role)
            if rule.op == "waiver":
                label = "waiver" if i else "alternative"
            if role == "condition" or (rule.op == "if" and not i):
                label = "condition"
            if rule.op == "if" and i and states[0] != TRUE:
                states.append(NA)
                continue
            status, gap, check, matched = visit(child, f"{path}.args.{i}", label, depth + 1)
            if (
                rule.op == "all"
                or (rule.op == "if" and i)
                or (rule.op in {"any", "waiver"} and status == UNKNOWN)
            ):
                progress |= matched
            states.append(status)
            gaps |= gap
            checks |= check
        state = combine(rule.op, states)
        if state in (TRUE, NA):
            gaps.clear()
            checks.clear()
        return state, gaps, checks, state == TRUE or (state == UNKNOWN and progress)

    if semantic and semantic.get("required"):
        state, missing, review, partial = visit(Rule.model_validate(semantic["required"]))
    else:
        state = UNKNOWN
        review.add("not_stated")
    if row.conflicts:
        state = CONFLICT
        review.update(row.conflicts)
    # Preferences must never qualify or disqualify someone.
    for i, test in enumerate((semantic or {}).get("preferences", [])):
        visit(Rule.model_validate(test), f"preferences.{i}", "preference")
    overall = {TRUE: "met", FALSE: "ineligible", CONFLICT: "conflict"}.get(
        state, "partial" if partial and state == UNKNOWN else "unknown"
    )
    return dict(
        overall=overall, trace=trace, missing=sorted(missing), review=sorted(review), url=row.url
    )
