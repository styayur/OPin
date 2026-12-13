"""Shared fixtures: a schema-valid record and the helpers to mutate it."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from crawler.models.opportunity import Opportunity


def make_opportunity(**overrides) -> dict:
    now = datetime(2026, 12, 13, 8, 0, tzinfo=UTC)
    payload = {
        "id": "mlh-2026-spring-hackathon",
        "title": "MLH 2026 Spring Hackathon",
        "title_norm": "mlh 2026 spring hackathon",
        "categories": ["hackathon"],
        "source": {
            "source_id": "mlh",
            "type": "organizer_official",
            "canonical_url": "https://mlh.io/seasons/2026/events",
        },
        "created_at": now,
        "updated_at": now,
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def opportunity_payload() -> dict:
    return make_opportunity()


@pytest.fixture
def opportunity(opportunity_payload) -> Opportunity:
    return Opportunity.model_validate(opportunity_payload)
