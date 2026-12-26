"""Versioned dataset envelope and reproducible, snapshot-scoped measurements."""

from collections import Counter
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from crawler.availability import LABELS, availability
from crawler.models.opportunity import Opportunity


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Declaration(Contract):
    text: str
    observed_at: AwareDatetime
    url: str
    applies_to_snapshot: bool


class DateContext(Contract):
    precision: Literal["year", "month", "date", "datetime"]
    timezone_basis: Literal["stated", "not_stated", "source_default"]
    stated_timezone: str | None


class Availability(Contract):
    basis: str = Field(json_schema_extra={"enum": sorted(LABELS)})
    verified_open: bool
    within_interval: bool
    refresh_due_at: AwareDatetime | None
    declaration: Declaration | None
    dates: dict[str, DateContext]


class Quality(Contract):
    last_verified: AwareDatetime | None
    evidenced_fields: int = Field(ge=0)
    availability: Availability
    risk_codes: list[str]


class Counts(Contract):
    publishable: int
    open_or_upcoming: int
    with_stated_deadline: int
    sources: int
    quarantined: int
    registered: int
    verified_open: int
    organizers: int
    exact_deadlines: int
    eligibility: int
    open: int
    change_since_prior: dict[str, int]


class DatasetV1(Contract):
    dataset: Literal["openopportunityindex"]
    schema_version: Literal[1]
    dataset_version: AwareDatetime
    software_version: str
    generated_at: AwareDatetime
    license: str
    attribution: str
    status_semantics: str
    counts: Counts
    coarse_dates: dict[str, dict[str, str]]
    quality: dict[str, Quality]
    items: list[Opportunity] = Field(min_length=1)

    @model_validator(mode="after")
    def check_links(self):
        ids = {o.id for o in self.items}
        if (
            len(ids) != len(self.items)
            or set(self.quality) != ids
            or self.coarse_dates.keys() - ids
            or self.dataset_version != self.generated_at
            or self.counts.publishable != len(ids)
        ):
            raise ValueError("Inconsistent snapshot identities")
        for item in self.items:
            q = self.quality[item.id]
            if (
                q.last_verified != item.verification.reviewed_at
                or q.last_verified != item.source.last_verified_at
                or (q.last_verified and q.last_verified > self.generated_at)
                or q.evidenced_fields != len(item.verification.field_evidence)
                or q.risk_codes != [w.code for w in item.verification.warnings]
                or q.availability
                != Availability.model_validate(availability(item, self.generated_at))
            ):
                raise ValueError(f"Inconsistent provenance for {item.id}")
        if self.counts.verified_open != sum(
            q.availability.verified_open for q in self.quality.values()
        ):
            raise ValueError("Inconsistent open count")
        return self


def dataset_schema():
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **DatasetV1.model_json_schema(),
    }


def quality_report(payload):
    data = DatasetV1.model_validate(payload)
    active = [o for o in data.items if o.status in {"open", "rolling", "upcoming"}]
    return {
        "schema_version": 1,
        "dataset_version": payload["dataset_version"],
        "records": len(data.items),
        "by_source": dict(sorted(Counter(o.source.source_id for o in data.items).items())),
        "by_basis": dict(
            sorted(Counter(q.availability.basis for q in data.quality.values()).items())
        ),
        "active": len(active),
        "active_within_interval": sum(
            data.quality[o.id].availability.within_interval for o in active
        ),
        "verified_open": data.counts.verified_open,
        "eligibility_notes": sum(bool(o.eligibility.note) for o in data.items),
        "observed_fields": dict(
            sorted(
                Counter(
                    key
                    for o in data.items
                    for key, proof in o.verification.field_evidence.items()
                    if proof.state == "observed"
                    and proof.excerpt
                    and not proof.conflict
                    and proof.method != "carry_forward"
                ).items()
            )
        ),
        "blind_accuracy": None,
        "false_open_rate": None,
    }
