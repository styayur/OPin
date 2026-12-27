"""Opportunity Schema v1 — the single canonical data model.

Every record that leaves the crawler (SQLite, public JSON, RSS, ICS, portal)
must validate against this model. Absence of evidence is represented as
``None``/``"unknown"``, never as a guessed value.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from crawler.security.urls import UnsafeURL, validate_public_url

SchemaVersion = Literal[1]

TriState = Literal["yes", "no", "unknown"]
DatePrecisionLevel = Literal["datetime", "date", "month", "year", "unknown"]
OpportunityStatus = Literal[
    "upcoming", "open", "closed", "cancelled", "unknown", "rolling", "archived"
]
SourceHealth = Literal["fresh", "stale", "unavailable", "quarantined", "unknown"]
SourceGrade = Literal["A", "B", "C", "D", "unknown"]
FeeStatus = Literal["free", "paid", "unknown", "not_applicable"]
EvidenceMethod = Literal["feed_field", "regex", "selector", "manual", "carry_forward"]
VerificationState = Literal["observed", "needs_review", "conflicted", "absent"]

CATEGORIES: frozenset[str] = frozenset(
    {
        "design",
        "literature",
        "photography",
        "academic_competition",
        "engineering_competition",
        "ai_competition",
        "hackathon",
        "innovation_entrepreneurship",
        "open_source",
        "research_academic",
        "scholarship_grant",
        "other",
    }
)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{5,71}$")
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")

# Public-facing text limits. Raw document bodies never enter this model.
SUMMARY_MAX = 600
EXCERPT_MAX = 280


class UnknownDateError(ValueError):
    """A date value does not match its declared precision."""


def _coerce_instant(value: Any) -> datetime | date | None:
    if value is None or isinstance(value, (datetime, date)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            # A date-only string has to stay a date: datetime.fromisoformat would
            # accept it at midnight and hand the reader a time nobody stated.
            return date.fromisoformat(text)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(text)
        except ValueError as exc:  # pragma: no cover - surfaced by caller
            raise ValueError(f"not an ISO 8601 date or datetime: {text!r}") from exc
    raise ValueError(f"unsupported date value: {value!r}")


class StrictDate:
    """Field type whose serialization must match the declared precision."""


def _check_precision(value: datetime | date | None, precision: str, field: str) -> None:
    """Reject fabricated precision: a coarse precision may not carry a time."""
    if value is None:
        return
    is_datetime = isinstance(value, datetime)
    if precision == "unknown":
        raise UnknownDateError(f"{field}: precision 'unknown' must not carry a value")
    if precision == "datetime":
        if not is_datetime:
            raise UnknownDateError(f"{field}: precision 'datetime' requires a time component")
        if value.tzinfo is None or value.utcoffset() is None:
            raise UnknownDateError(f"{field}: precision 'datetime' requires a UTC offset")
        return
    if is_datetime:
        raise UnknownDateError(f"{field}: precision '{precision}' must not carry a time component")


class FieldEvidence(BaseModel):
    """Where a value came from, so a reader can re-check it."""

    model_config = ConfigDict(extra="forbid")

    source_url: str
    observed_at: datetime
    excerpt: str | None = Field(
        default=None, max_length=EXCERPT_MAX, description="Short verbatim quote, not the full page."
    )
    method: EvidenceMethod = "regex"
    state: VerificationState = "observed"
    conflict: bool = False
    conflict_note: str | None = Field(default=None, max_length=280)

    @field_validator("source_url")
    @classmethod
    def _url_is_safe(cls, v: str) -> str:
        return validate_public_url(v, require_https=True)

    @field_validator("excerpt")
    @classmethod
    def _excerpt_is_plain_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = strip_control(v)
        return cleaned or None


class Organization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    role: Literal["organizer", "co_organizer", "host", "sponsor", "unknown"] = "organizer"

    @field_validator("name")
    @classmethod
    def _clean(cls, v: str) -> str:
        out = strip_control(v)
        if not out:
            raise ValueError("organization name is empty after normalization")
        return out


class Eligibility(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_only: TriState = "unknown"
    individual_allowed: TriState = "unknown"
    team_allowed: TriState = "unknown"
    regions: list[str] = Field(default_factory=list, max_length=20)
    note: str | None = Field(default=None, max_length=SUMMARY_MAX)

    @field_validator("regions")
    @classmethod
    def _clean_regions(cls, v: list[str]) -> list[str]:
        return sorted({strip_control(x) for x in v if strip_control(x)})


class EntryFee(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: FeeStatus = "unknown"
    amount: Annotated[float | None, Field(ge=0)] = None
    currency: str | None = None
    note: str | None = Field(default=None, max_length=SUMMARY_MAX)

    @field_validator("currency")
    @classmethod
    def _iso_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not _CURRENCY_RE.match(v):
            raise ValueError("currency must be a 3-letter ISO 4217 code")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        # An unpublished fee is never "free"; a stated amount needs "paid".
        if self.status in ("unknown", "not_applicable") and self.amount is not None:
            raise ValueError(f"entry_fee.status={self.status} cannot carry an amount")
        if self.status == "free" and (self.amount is not None or self.currency):
            raise ValueError("entry_fee.status=free must not carry an amount or currency")
        if self.status == "paid" and self.amount is None and self.note is None:
            raise ValueError("entry_fee.status=paid requires an amount or an explanatory note")
        if self.currency and self.amount is None:
            raise ValueError("currency requires an amount")
        return self


class Prize(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(default=None, max_length=SUMMARY_MAX)
    amount: Annotated[float | None, Field(ge=0)] = None
    currency: str | None = None
    # Guards against reading a total prize pool as a single award.
    amount_basis: Literal["single_award", "total_pool", "per_award_range", "unknown"] = "unknown"

    @field_validator("currency")
    @classmethod
    def _iso_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not _CURRENCY_RE.match(v):
            raise ValueError("currency must be a 3-letter ISO 4217 code")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.amount is not None and self.amount_basis == "unknown":
            raise ValueError("prize.amount requires an explicit amount_basis")
        if self.amount is None and self.amount_basis != "unknown":
            raise ValueError("prize.amount_basis without an amount is meaningless")
        if self.currency and self.amount is None:
            raise ValueError("prize currency requires an amount")
        return self


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    type: Literal[
        "organizer_official",
        "authorized_republisher",
        "university_announcement",
        "government_announcement",
        "third_party_discovery",
        "unknown",
    ] = "unknown"
    canonical_url: str
    application_url: str | None = None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    last_verified_at: datetime | None = None
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    health: SourceHealth = "unknown"

    @field_validator("canonical_url")
    @classmethod
    def _canonical_is_safe(cls, v: str) -> str:
        return validate_public_url(v, require_https=True)

    @field_validator("application_url")
    @classmethod
    def _application_is_safe(cls, v: str | None) -> str | None:
        if v is None:
            return None
        try:
            return validate_public_url(v, require_https=True)
        except UnsafeURL:
            # A plain-HTTP or malformed application link is kept as inert text so
            # the portal can still surface it as a risk signal, never as a link.
            return None


class RiskWarning(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[a-z0-9_.]{3,64}$")
    detail: str = Field(max_length=300)
    field: str | None = Field(default=None, max_length=64)

    @field_validator("detail")
    @classmethod
    def _plain(cls, v: str) -> str:
        return strip_control(v)


class Verification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_grade: SourceGrade = "unknown"
    field_evidence: dict[str, FieldEvidence] = Field(default_factory=dict)
    warnings: list[RiskWarning] = Field(default_factory=list)
    reviewed_at: datetime | None = None
    review_note: str | None = Field(default=None, max_length=SUMMARY_MAX)


def strip_control(text: str) -> str:
    """Trim, collapse whitespace and drop characters that could break output formats."""
    if not text:
        return ""
    cleaned = "".join(ch if ch == "\n" or (ch >= " " and ch != "\x7f") else " " for ch in text)
    cleaned = re.sub(r"[ \t\r\f\v]+", " ", cleaned)
    cleaned = re.sub(r" ?\n ?", " ", cleaned)
    return cleaned.strip()


class Opportunity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion = 1
    id: str
    title: str = Field(min_length=1, max_length=300)
    title_norm: str = Field(min_length=1, max_length=300)
    categories: list[str] = Field(min_length=1, max_length=6)
    organizers: list[Organization] = Field(default_factory=list, max_length=10)
    co_organizers: list[Organization] = Field(default_factory=list, max_length=10)
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX)

    published_at: datetime | date | None = None
    registration_opens_at: datetime | date | None = None
    registration_deadline: datetime | date | None = None
    submission_deadline: datetime | date | None = None
    # The event itself runs between these. Never exchanged for a deadline: a
    # hackathon that ends on Sunday did not close submissions on Sunday.
    event_start: datetime | date | None = None
    event_end: datetime | date | None = None
    timezone: str | None = Field(default=None, max_length=64)
    date_precision: dict[str, DatePrecisionLevel] = Field(default_factory=dict)

    eligibility: Eligibility = Field(default_factory=Eligibility)
    entry_fee: EntryFee = Field(default_factory=EntryFee)
    prize: Prize = Field(default_factory=Prize)
    copyright_terms: str | None = Field(default=None, max_length=SUMMARY_MAX)
    # Verbatim deadline wording when the source states one but does not say
    # whether it gates registration or submission. Never used to fill a slot.
    deadline_note: str | None = Field(default=None, max_length=EXCERPT_MAX)

    source: SourceRef
    alternates: list[SourceRef] = Field(default_factory=list, max_length=10)
    verification: Verification = Field(default_factory=Verification)
    status: OpportunityStatus = "unknown"

    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("id")
    @classmethod
    def _stable_id(cls, v: str) -> str:
        if not _ID_RE.match(v):
            raise ValueError("id must be a lowercase, URL-safe stable token of 6-72 chars")
        return v

    @field_validator("title", "title_norm")
    @classmethod
    def _plain_text(cls, v: str) -> str:
        out = strip_control(v)
        if not out:
            raise ValueError("text became empty after normalization")
        return out

    @field_validator("summary", "copyright_terms", "deadline_note")
    @classmethod
    def _plain_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return strip_control(v) or None

    @field_validator("categories")
    @classmethod
    def _known_categories(cls, v: list[str]) -> list[str]:
        unknown = [c for c in v if c not in CATEGORIES]
        if unknown:
            raise ValueError(f"unknown categories: {unknown}")
        return sorted(set(v))

    @field_validator(
        "published_at",
        "registration_opens_at",
        "registration_deadline",
        "submission_deadline",
        "event_start",
        "event_end",
        mode="before",
    )
    @classmethod
    def _parse_dates(cls, v: Any) -> datetime | date | None:
        return _coerce_instant(v)

    @model_validator(mode="after")
    def _cross_field_rules(self) -> Self:
        for key, value in (
            ("published_at", self.published_at),
            ("registration_opens_at", self.registration_opens_at),
            ("registration_deadline", self.registration_deadline),
            ("submission_deadline", self.submission_deadline),
            ("event_start", self.event_start),
            ("event_end", self.event_end),
        ):
            _check_precision(value, self.date_precision.get(key, "unknown"), key)
        if self.date_precision.get("submission_deadline", "unknown") == "unknown" and value_is_set(
            self.submission_deadline
        ):  # pragma: no cover - guarded by loop above
            raise UnknownDateError("submission_deadline set without precision")

        # Registration cannot close before it opens.
        if (
            self.event_start is not None
            and self.event_end is not None
            and comparable(self.event_start) > comparable(self.event_end)
        ):
            raise ValueError("event_start is after event_end")
        if (
            self.registration_opens_at is not None
            and self.registration_deadline is not None
            and comparable(self.registration_opens_at) > comparable(self.registration_deadline)
        ):
            raise ValueError("registration_opens_at is after registration_deadline")
        if self.published_at is not None and self.registration_opens_at is not None:
            if comparable(self.published_at) > comparable(self.registration_opens_at) + 366:
                raise ValueError("published_at is implausibly later than registration_opens_at")

        if self.status == "cancelled":
            note = self.verification.review_note or "cancelled"
            if not any(
                w.code == "source_declared_cancellation" for w in self.verification.warnings
            ):
                raise ValueError(
                    "status 'cancelled' requires a source_declared_cancellation warning "
                    f"(note: {note[:1]}...)"
                )

        # A publishable record must carry a traceable, click-safe origin.
        if not self.source.canonical_url.lower().startswith("https://"):
            raise ValueError("source.canonical_url must be HTTPS")
        return self


def value_is_set(value: Any) -> bool:
    return value is not None


def comparable(value: datetime | date) -> int:
    """Day-resolution ordinal, so date and datetime values stay orderable together."""
    if isinstance(value, datetime):
        return value.date().toordinal()
    return value.toordinal()


DATE_FIELDS: tuple[str, ...] = (
    "published_at",
    "registration_opens_at",
    "registration_deadline",
    "submission_deadline",
    "event_start",
    "event_end",
)

__all__ = [
    "CATEGORIES",
    "DATE_FIELDS",
    "EXCERPT_MAX",
    "SUMMARY_MAX",
    "Eligibility",
    "EntryFee",
    "FieldEvidence",
    "Opportunity",
    "Organization",
    "Prize",
    "RiskWarning",
    "SourceRef",
    "UnknownDateError",
    "UnsafeURL",
    "Verification",
    "comparable",
    "strip_control",
    "value_is_set",
]
