"""Source registry schema.

An entry here is a *promise about a website*, checked against reality by
``sources check`` before it may be enabled. Nothing is crawled unless it is
enabled, and nothing is enabled unless its policy review is approved.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from crawler.security.urls import UnsafeURL, parse_url, validate_public_url

ReviewStatus = Literal["approved", "pending", "rejected", "not_reviewed"]
SourceType = Literal[
    "organizer_official",
    "authorized_republisher",
    "university_announcement",
    "government_announcement",
    "third_party_discovery",
    "unknown",
]
GRADE_BY_TYPE: dict[str, str] = {
    "organizer_official": "A",
    "authorized_republisher": "B",
    "university_announcement": "B",
    "government_announcement": "B",
    "third_party_discovery": "C",
    "unknown": "unknown",
}
_HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9-]{1,61})+$")


class PolicyReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ReviewStatus = "not_reviewed"
    reviewed_at: date | None = None
    reviewer: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=600)
    robots_url: str | None = None
    robots_allows: bool | None = None
    robots_summary: str | None = Field(default=None, max_length=400)
    has_rss_or_api: bool | None = None
    requires_login: bool = False
    rate_limited: bool | None = None
    redistribution_terms: str | None = Field(default=None, max_length=400)
    publisher_identity: str | None = Field(default=None, max_length=300)

    @field_validator("robots_url")
    @classmethod
    def _robots_https(cls, v: str | None) -> str | None:
        return validate_public_url(v) if v else None


class SourceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{2,60}$")
    name: str = Field(min_length=2, max_length=120)
    homepage: str
    enabled: bool = False
    source_type: SourceType = "unknown"
    expected_grade: Literal["A", "B", "C", "D", "unknown"] = "unknown"
    languages: list[str] = Field(default_factory=lambda: ["zh"])
    region_hint: str | None = Field(default=None, max_length=40)
    timezone: str | None = Field(default=None, max_length=64)
    allowed_hosts: list[str] = Field(min_length=1, max_length=6)
    entry_urls: list[str] = Field(min_length=1, max_length=8)
    detail_path_prefixes: list[str] = Field(default_factory=list, max_length=10)
    adapter: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9_]+$")
    adapter_config: dict[str, Any] = Field(default_factory=dict)
    crawl_interval_hours: int = Field(default=24, ge=6, le=24 * 30)
    requests_per_second: float = Field(default=1.0, gt=0, le=1.0)
    max_requests_per_run: int = Field(default=15, ge=1, le=40)
    max_bytes_per_response: int = Field(default=1_500_000, ge=1024, le=8_000_000)
    policy_review: PolicyReview = Field(default_factory=PolicyReview)
    tags: list[str] = Field(default_factory=list, max_length=8)
    offline_fixture: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=600)
    added_on: date | None = None
    contact: str | None = Field(default=None, max_length=120)

    @field_validator("homepage")
    @classmethod
    def _homepage_https(cls, v: str) -> str:
        return validate_public_url(v)

    @field_validator("allowed_hosts")
    @classmethod
    def _hosts_are_plain(cls, v: list[str]) -> list[str]:
        out = []
        for host in v:
            lowered = host.strip().lower()
            if not _HOSTNAME_RE.match(lowered):
                raise ValueError(f"invalid hostname {host!r}")
            out.append(lowered)
        return sorted(set(out))

    @field_validator("entry_urls")
    @classmethod
    def _entries_https(cls, v: list[str]) -> list[str]:
        return [validate_public_url(u) for u in v]

    @field_validator("detail_path_prefixes")
    @classmethod
    def _prefixes_are_paths(cls, v: list[str]) -> list[str]:
        out = []
        for raw in v:
            prefix = raw.strip()
            if not prefix.startswith("/") or ".." in prefix:
                raise ValueError(f"detail path prefix must be an absolute path: {raw!r}")
            out.append(prefix)
        return out

    @model_validator(mode="after")
    def _registry_rules(self) -> Self:
        entry_hosts = {parse_url(u).host for u in self.entry_urls}
        outside = entry_hosts - set(self.allowed_hosts)
        if outside:
            raise ValueError(f"entry_urls reference hosts outside allowed_hosts: {sorted(outside)}")

        if self.expected_grade == "unknown":
            object.__setattr__(self, "expected_grade", GRADE_BY_TYPE[self.source_type])

        # The whole safety story depends on this gate.
        if self.enabled and self.policy_review.status != "approved":
            raise ValueError(
                f"source {self.id} cannot be enabled while policy_review.status="
                f"{self.policy_review.status!r}"
            )
        if self.enabled and self.policy_review.robots_allows is False:
            raise ValueError("enabled source has a negative robots decision")
        if self.policy_review.status == "approved" and self.policy_review.reviewed_at is None:
            raise ValueError("approved review requires reviewed_at")
        if self.policy_review.status == "approved" and self.policy_review.robots_allows is None:
            raise ValueError("approved review must record a robots.txt decision")
        return self

    def as_row(self, health: str = "unknown", last_error: str | None = None) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "enabled": int(self.enabled),
            "source_type": self.source_type,
            "grade": self.expected_grade,
            "adapter": self.adapter,
            "health": health,
            "last_run_at": None,
            "last_error": last_error,
            "consecutive_failures": 0,
            "review_status": self.policy_review.status,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    generated_note: str | None = None
    sources: list[SourceSpec] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        seen = set()
        for spec in self.sources:
            if spec.id in seen:
                raise ValueError(f"duplicate source id {spec.id!r}")
            seen.add(spec.id)
        return self

    def get(self, source_id: str) -> SourceSpec | None:
        return next((s for s in self.sources if s.id == source_id), None)

    def enabled_sources(self) -> list[SourceSpec]:
        return [s for s in self.sources if s.enabled]


class RegistryError(RuntimeError):
    pass


__all__ = ["GRADE_BY_TYPE", "PolicyReview", "Registry", "RegistryError", "SourceSpec", "UnsafeURL"]
