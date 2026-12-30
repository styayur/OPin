"""Read-only Nexus v1. All time-sensitive claims are re-evaluated at read time."""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from crawler.security.urls import validate_public_url

Layer = Literal["verified", "radar", "archive"]
DEFAULT = Path("docs/api/v1/index.json")
DIMENSIONS = (
    "nationality",
    "age",
    "discipline",
    "degree",
    "language",
    "location",
    "fee",
    "funding",
)
TERMS = {
    "科研": ["research", "science", "科学"],
    "实习": ["intern", "interns", "internship", "internships", "student programme", "co-op"],
    "开源": ["open source", "open_source", "nlnet", "gsoc"],
    "资助": ["grant", "funding", "fellowship", "fund", "奖助"],
    "奖学金": ["scholarship", "scholars"],
    "交流": ["exchange", "summer school"],
    "竞赛": ["challenge", "competition", "contest", "hackathon", "比赛"],
    "创业": ["entrepreneurship", "innovation", "startup", "创新"],
    "会议": ["conference", "symposium", "workshop", "征稿", "cfp"],
    "人工智能": ["artificial intelligence", "machine learning", "机器学习", "ai"],
    "机械": ["mechanical", "mechanics"],
    "机器人": ["robotics", "robot"],
    "量子": ["quantum"],
    "环境": ["environment", "climate", "气候"],
    "工程": ["engineering", "engineer"],
    "数学": ["mathematics", "math"],
    "物理": ["physics", "physical"],
    "日本": ["japan", "oist", "kyoto", "tokyo"],
    "计算机": ["computer science", "computing"],
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Record(Strict):
    id: str = Field(pattern=r"^[a-z0-9_-]{3,72}$")
    title: str = Field(min_length=1, max_length=600)
    source: str
    url: str
    kind: str
    organizer: str = ""
    location: str = ""
    field: str = ""
    program: str = ""
    series: str = ""
    edition: str = ""
    opens: str = ""
    deadline: str = ""
    status: Literal["open", "upcoming", "unknown", "closed", "unavailable"] = "unknown"
    observed: str = ""
    expires: str = ""
    official: bool = False
    evidence: dict
    rules: dict = Field(default_factory=dict)
    alternatives: list[dict] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    layer: Layer = "radar"
    updated: str = ""

    @field_validator("url")
    @classmethod
    def safe_link(cls, value):
        validate_public_url(value, require_https=True)
        return value

    @field_validator("opens", "deadline", "observed", "expires", "updated")
    @classmethod
    def valid_stamp(cls, value, info):
        if value:
            if info.field_name in {"opens", "deadline"} and len(value) == 10:
                date.fromisoformat(value)
            elif datetime.fromisoformat(value).tzinfo is None:
                raise ValueError("Missing time zone")
        return value


def moment(value):
    return datetime.fromisoformat(value)


def bounds(value):
    """No guessed local midnight. A date spans the full global range of civil days."""
    if len(value) == 10:
        day = moment(value).replace(tzinfo=UTC)
        return day - timedelta(hours=14), day + timedelta(hours=36)
    return moment(value), moment(value)


def classify(row, now):
    if row.conflicts:
        return "radar"
    if row.status == "closed" or (row.deadline and now >= bounds(row.deadline)[1]):
        return "archive"
    if not (
        row.status != "unavailable"
        and row.official
        and row.observed
        and row.expires
        and moment(row.observed) <= now < moment(row.expires)
        and row.status == "open"
        and row.evidence.get("declaration")
    ):
        return "radar"
    if (row.opens and moment(row.observed) < bounds(row.opens)[1]) or (
        row.deadline and now >= bounds(row.deadline)[0]
    ):
        return "radar"
    return "verified"


def fold(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def matches(row, q):
    text = fold(
        " ".join(
            [
                row.title,
                row.source,
                row.kind,
                row.organizer,
                row.location,
                row.field,
                row.program,
                row.series,
                row.edition,
            ]
        )
    )
    for word in fold(q).split():
        choices = next(([k, *v] for k, v in TERMS.items() if word in [k, *v]), [word])
        if not any(
            re.search(r"\b" + re.escape(w) + r"\b", text)
            if w in {"intern", "interns", "co-op"} or (w.isascii() and len(w) <= 3)
            else w in text
            for w in choices
        ):
            return False
    return True


class Profile(Strict):
    nationality: str = Field(default="", max_length=64)
    age: int | None = Field(default=None, ge=0, le=120, strict=True)
    discipline: str = Field(default="", max_length=100)
    degree: str = Field(default="", max_length=60)
    target_degree: str = Field(default="", max_length=60)
    language: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=100)
    fee: Literal["", "free", "paid"] = ""
    funding: Literal["", "funded", "unfunded"] = ""
    enrollment: str = Field(default="", max_length=64)
    graduation_year: int | None = Field(default=None, ge=1900, le=2200, strict=True)
    admission_year: int | None = Field(default=None, ge=1900, le=2200, strict=True)
    study_year: int | None = Field(default=None, ge=1, le=30, strict=True)
    semesters: int | None = Field(default=None, ge=0, le=100, strict=True)
    invited: Literal["", "yes", "no"] = ""
    kaust_affiliation: Literal["", "yes", "no"] = ""
    gpa_scale: float | None = Field(default=None, ge=0.01, le=100, strict=True)
    partners: int | None = Field(default=None, ge=0, le=1000000, strict=True)
    team_size: int | None = Field(default=None, ge=1, le=1000000, strict=True)
    gpa: float | None = Field(default=None, ge=0, le=100, strict=True)
    rank_percent: float | None = Field(default=None, ge=0, le=100, strict=True)
    work_years: float | None = Field(default=None, ge=0, le=120, strict=True)
    membership_years: float | None = Field(default=None, ge=0, le=120, strict=True)
    residence: str = Field(default="", max_length=100)
    study_country: str = Field(default="", max_length=64)
    institution_country: str = Field(default="", max_length=64)
    target_country: str = Field(default="", max_length=64)
    institution_type: str = Field(default="", max_length=100)
    applicant: str = Field(default="", max_length=64)
    nomination: Literal["", "yes", "no"] = ""
    academician: Literal["", "yes", "no"] = ""
    approval: Literal["", "yes", "no"] = ""
    equivalent: Literal["", "yes", "no"] = ""
    full_time: Literal["", "yes", "no"] = ""
    final_two_years: Literal["", "yes", "no"] = ""
    graduate_before_start: Literal["", "yes", "no"] = ""
    english_medium: Literal["", "yes", "no"] = ""
    maintenance_only: Literal["", "yes", "no"] = ""
    open_license: Literal["", "yes", "no"] = ""
    work_permit: str = Field(default="", max_length=64)
    visa: str = Field(default="", max_length=64)
    ielts: float | None = Field(default=None, ge=0, le=9, strict=True)
    ielts_component: float | None = Field(default=None, ge=0, le=9, strict=True)
    toefl: float | None = Field(default=None, ge=0, le=120, strict=True)
    birth_date: date | None = None
    project_start: date | None = None
    project_end: date | None = None

    @field_validator("birth_date", "project_start", "project_end", mode="before")
    @classmethod
    def civil_date(cls, value):
        if (
            value is not None
            and not isinstance(value, date)
            and (not isinstance(value, str) or date.fromisoformat(value).isoformat() != value)
        ):
            raise ValueError("Use a civil date")
        return value


def evaluate(row, profile, now):
    """Match only explicit constraints. A partial rule never implies overall eligibility."""
    result = {}
    for dim in DIMENSIONS:
        rule = row.rules.get(dim)
        value = getattr(profile, dim)
        state = "unknown"
        reason = "no_rule"
        if rule:
            expiry = rule.get("expires") or row.expires
            if row.conflicts or row.status == "unavailable":
                reason = "conflict_or_unavailable"
            elif (
                not expiry
                or not row.observed
                or not row.expires
                or not moment(row.observed) <= now < min(moment(expiry), moment(row.expires))
            ):
                reason = "expired"
            elif value is None or value == "":
                reason = "no_profile"
            elif not rule.get("evidence"):
                reason = "missing_evidence"
            else:
                reason = rule["evidence"]
                values = {fold(x) for x in str(value).split(",")}
                if dim == "age" and ("min" in rule or "max" in rule):
                    state = (
                        "match"
                        if rule.get("min", 0) <= value <= rule.get("max", 120)
                        else "mismatch"
                    )
                elif values.intersection(rule.get("deny", [])):
                    state = "mismatch"
                elif values.intersection(rule.get("allow", [])):
                    state = "match"
                elif rule.get("exclusive"):
                    state = "mismatch"
                else:
                    state = "review"
        result[dim] = {"state": state, "reason": reason}
    states = {r["state"] for r in result.values()}
    summary = next((s for s in ("mismatch", "review", "unknown") if s in states), "match")
    restriction = row.evidence.get("applicant_restriction")
    if (
        restriction
        and summary != "mismatch"
        and not row.conflicts
        and row.status != "unavailable"
        and row.observed
        and row.expires
        and moment(row.observed) <= now < moment(row.expires)
    ):
        return {"result": "review", "dimensions": result, "applicant_restriction": restriction}
    return {"result": summary, "dimensions": result}


class Query(Strict):
    q: str = Field(default="", max_length=250)
    id: str = Field(default="", max_length=72)
    source: str = Field(default="", max_length=80)
    kind: str = Field(default="", max_length=80)
    layer: Literal["all", "verified", "radar", "archive", "active"] = "active"
    sort: Literal["deadline", "updated", "title", "eligibility", "funding", "completeness"] = (
        "deadline"
    )
    discipline: str = Field(default="", max_length=64)
    opportunity_type: str = Field(default="", max_length=64)
    flags: list[str] = Field(default_factory=list, max_length=20)
    keep_unknown: bool = False
    decision: Literal["", "met", "ineligible", "partial", "unknown", "conflict", "review"] = ""
    after: date | None = None
    offset: int = Field(default=0, ge=0, strict=True)
    limit: int = Field(default=20, ge=1, le=100, strict=True)
    before: date | None = None
    since: datetime | None = None
    profile: Profile | None = None
    mainland: bool = False

    @field_validator("since")
    @classmethod
    def require_zone(cls, v):
        if v and v.tzinfo is None:
            raise ValueError("Missing time zone")
        return v


class Index(Strict):
    version: Literal[1] = 1
    license: Literal["NOASSERTION"] = "NOASSERTION"
    generated: str
    attribution: list[str]
    sources: dict
    items: list[Record] = Field(min_length=1)

    @classmethod
    def read(cls, path=DEFAULT):
        return cls.model_validate_json(Path(path).read_bytes())

    def query(self, query, *, now=None, deadlines=False):
        from crawler.actionability import STRICT, coverage
        from crawler.cognition import current_facets, decide, describe

        now = now or datetime.now(UTC)
        profile = query.profile
        if query.mainland:
            profile = (profile or Profile()).model_copy(
                update={"nationality": "CN", "degree": "bachelor"}
            )
        hits = []
        insights = {}
        funding_rank = {}
        expanded = bool(
            query.flags
            or query.discipline
            or query.opportunity_type
            or query.decision
            or query.sort in {"eligibility", "funding", "completeness"}
        )
        for r in self.items:
            layer = classify(r, now)
            if (
                (query.id and r.id != query.id)
                or (
                    query.layer not in ("all", layer)
                    and not (query.layer == "active" and layer != "archive")
                )
                or (query.source and r.source != query.source)
                or (query.kind and query.kind != r.kind)
                or (query.since and moment(r.updated) <= query.since)
                or (query.q and not matches(r, query.q))
            ):
                continue
            if deadlines or query.before or query.after:
                if not r.deadline or r.status == "unavailable" or r.conflicts:
                    if deadlines or not query.keep_unknown:
                        continue
                else:
                    day = date.fromisoformat(r.deadline[:10])
                    if (query.before and day > query.before) or (query.after and day < query.after):
                        continue
            match = evaluate(r, profile, now) if profile else None
            if query.mainland and decide(r, describe(r), profile, now)["overall"] == "ineligible":
                continue
            if expanded:
                semantic = describe(r)
                if (
                    query.opportunity_type
                    and query.opportunity_type not in semantic["types"]
                    and not (query.keep_unknown and semantic["types"] == ["other"])
                ):
                    continue
                if (
                    query.discipline
                    and query.discipline not in semantic["disciplines"]
                    and not (
                        query.discipline == "engineering" and "engineering" in semantic["flags"]
                    )
                    and (semantic["disciplines"] or not query.keep_unknown)
                ):
                    continue
                flags, excluded = current_facets(r, semantic, now)
                if strict := STRICT.intersection(query.flags):
                    proofs = coverage(r, semantic, now)
                    if not all(proofs[k] for k in strict):
                        continue
                    flags.update(strict)
                if any(
                    f in excluded or (f not in flags and not query.keep_unknown)
                    for f in query.flags
                ):
                    continue
                if query.sort == "funding":
                    funding_rank[r.id] = (
                        3
                        if "full" in flags
                        else 2
                        if "stipend" in flags
                        else int("funded" in flags)
                    )
                decision = decide(r, semantic, profile or Profile(), now)
                overall = decision["overall"]
                if query.decision == "review":
                    if overall == "ineligible":
                        continue
                elif query.decision and query.decision != overall:
                    continue
                insights[r.id] = {"semantic": semantic, "decision": decision}
            hits.append((r, layer, match))
        hits.sort(key=lambda h: h[0].id)
        if query.sort == "updated":
            hits.sort(key=lambda h: moment(h[0].updated), reverse=True)
        elif query.sort == "title":
            hits.sort(key=lambda h: fold(h[0].title))
        elif query.sort == "eligibility":
            priorities = ["met", "partial", "unknown", "conflict", "ineligible"]
            hits.sort(key=lambda h: priorities.index(insights[h[0].id]["decision"]["overall"]))
        elif query.sort == "funding":
            hits.sort(key=lambda h: -funding_rank[h[0].id])
        elif query.sort == "completeness":
            hits.sort(key=lambda h: -len(insights[h[0].id]["semantic"]["facts"]))
        else:
            hits.sort(
                key=lambda h: (
                    bool(
                        query.mainland
                        and not deadlines
                        and query.layer == "active"
                        and h[0].kind in {"grant", "research funding"}
                    ),
                    h[1] != "verified" if query.layer == "active" and not deadlines else False,
                    bounds(h[0].deadline)[0] if h[0].deadline else datetime.max.replace(tzinfo=UTC),
                )
            )
        end = query.offset + query.limit
        return {
            "version": 1,
            "snapshot": self.generated,
            "as_of": now.isoformat(),
            "total": len(hits),
            "next_offset": end if end < len(hits) else None,
            "items": [
                {**r.model_dump(), "layer": layer, "match": match, **insights.get(r.id, {})}
                for r, layer, match in hits[query.offset : end]
            ],
        }
