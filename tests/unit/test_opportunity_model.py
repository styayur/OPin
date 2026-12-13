"""Schema v1 refuses to represent a guess as a fact."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from crawler.models.opportunity import EntryFee, Opportunity, Prize
from tests.conftest import make_opportunity


def test_minimal_record_is_valid(opportunity: Opportunity) -> None:
    assert opportunity.schema_version == 1
    assert opportunity.status == "unknown"
    assert opportunity.entry_fee.status == "unknown"
    assert opportunity.prize.amount_basis == "unknown"


def test_https_origin_is_mandatory() -> None:
    with pytest.raises(ValidationError, match="plain HTTP"):
        Opportunity.model_validate(
            make_opportunity(
                source={
                    "source_id": "mlh",
                    "canonical_url": "http://mlh.io/seasons/2026/events",
                }
            )
        )


def test_private_origin_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Opportunity.model_validate(
            make_opportunity(source={"source_id": "x", "canonical_url": "https://127.0.0.1/notice"})
        )


def test_unknown_category_is_rejected() -> None:
    with pytest.raises(ValidationError, match="unknown categories"):
        Opportunity.model_validate(make_opportunity(categories=["birdwatching"]))


def test_category_set_is_deduplicated_and_sorted(opportunity_payload) -> None:
    opportunity_payload["categories"] = ["hackathon", "design", "hackathon"]
    record = Opportunity.model_validate(opportunity_payload)
    assert record.categories == ["design", "hackathon"]


def test_precision_unknown_may_not_carry_a_value(opportunity_payload) -> None:
    opportunity_payload["submission_deadline"] = date(2026, 3, 1)
    with pytest.raises(ValidationError, match="precision"):
        Opportunity.model_validate(opportunity_payload)


def test_coarse_precision_may_not_carry_a_time(opportunity_payload) -> None:
    opportunity_payload["submission_deadline"] = datetime(2026, 3, 1, 9, 0)
    opportunity_payload["date_precision"] = {"submission_deadline": "date"}
    with pytest.raises(ValidationError, match="must not carry a time"):
        Opportunity.model_validate(opportunity_payload)


def test_datetime_precision_needs_an_offset(opportunity_payload) -> None:
    opportunity_payload["submission_deadline"] = datetime(2026, 3, 1, 9, 0)
    opportunity_payload["date_precision"] = {"submission_deadline": "datetime"}
    with pytest.raises(ValidationError, match="UTC offset"):
        Opportunity.model_validate(opportunity_payload)


def test_datetime_precision_accepts_an_aware_moment(opportunity_payload) -> None:
    opportunity_payload["submission_deadline"] = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
    opportunity_payload["date_precision"] = {"submission_deadline": "datetime"}
    assert Opportunity.model_validate(opportunity_payload).submission_deadline is not None


def test_registration_cannot_close_before_it_opens(opportunity_payload) -> None:
    opportunity_payload["registration_opens_at"] = date(2026, 5, 1)
    opportunity_payload["registration_deadline"] = date(2026, 4, 1)
    opportunity_payload["date_precision"] = {
        "registration_opens_at": "date",
        "registration_deadline": "date",
    }
    with pytest.raises(ValidationError, match="after registration_deadline"):
        Opportunity.model_validate(opportunity_payload)


def test_cancellation_needs_a_warning(opportunity_payload) -> None:
    opportunity_payload["status"] = "cancelled"
    with pytest.raises(ValidationError, match="source_declared_cancellation"):
        Opportunity.model_validate(opportunity_payload)


def test_cancellation_with_warning_is_allowed(opportunity_payload) -> None:
    opportunity_payload["status"] = "cancelled"
    opportunity_payload["verification"] = {
        "warnings": [
            {
                "code": "source_declared_cancellation",
                "detail": "the notice says the event is called off",
            }
        ]
    }
    assert Opportunity.model_validate(opportunity_payload).status == "cancelled"


def test_instable_id_shape() -> None:
    with pytest.raises(ValidationError, match="stable token"):
        Opportunity.model_validate(make_opportunity(id="A"))


def test_unpublished_fee_is_never_free() -> None:
    with pytest.raises(ValidationError, match="cannot carry an amount"):
        EntryFee(status="unknown", amount=50.0, currency="CNY")


def test_free_fee_may_not_carry_an_amount() -> None:
    with pytest.raises(ValidationError, match="must not carry"):
        EntryFee(status="free", amount=0.0)


def test_paid_fee_needs_an_amount_or_a_note() -> None:
    with pytest.raises(ValidationError, match="requires an amount"):
        EntryFee(status="paid")
    assert EntryFee(status="paid", note="tiered, see the notice").amount is None


def test_prize_amount_needs_a_basis() -> None:
    with pytest.raises(ValidationError, match="amount_basis"):
        Prize(amount=10_000.0, currency="CNY")


def test_prize_basis_without_amount_is_rejected() -> None:
    with pytest.raises(ValidationError, match="without an amount"):
        Prize(amount_basis="total_pool")


def test_currency_must_be_iso_4217() -> None:
    with pytest.raises(ValidationError, match="ISO 4217"):
        Prize(amount=1.0, currency="RMB¥")


def test_control_characters_never_survive_into_text(opportunity_payload) -> None:
    opportunity_payload["title"] = "  Contest\x00\nName  "
    record = Opportunity.model_validate(opportunity_payload)
    assert record.title == "Contest Name"


def test_extra_keys_are_rejected(opportunity_payload) -> None:
    opportunity_payload["guessed_confidence"] = 0.9
    with pytest.raises(ValidationError):
        Opportunity.model_validate(opportunity_payload)
