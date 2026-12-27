"""Risk detection: what a reader should doubt about a record.

Each warning is a *code* plus the field it concerns, so the portal can show the
reason instead of quietly hiding the record, and so the publication gate can act
on a stable vocabulary rather than on prose.
"""

from __future__ import annotations

from datetime import date, datetime

from crawler.models.opportunity import RiskWarning, value_is_set

# Warnings the publication gate refuses to publish over. Everything else is shown.
BLOCKING: frozenset[str] = frozenset(
    {
        "title_without_evidence",
        "canonical_url_unsafe",
        "conflicting_deadlines",
        "conflicting_fee_statement",
        "detail_page_unreadable",
    }
)
# A notice with almost no text yields confident-looking empty fields, which is worse.
MIN_BODY_CHARS = 240
_DATE_KEYS = (
    "published_at",
    "registration_deadline",
    "submission_deadline",
    "event_start",
    "event_end",
)


def _day(value: date | datetime | None) -> date | None:
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def detect_risks(opp, *, today: date, detail_fetched: bool = True) -> list[RiskWarning]:
    out = [w for w in opp.verification.warnings if w.code == "source_declared_cancellation"]
    evidence = opp.verification.field_evidence

    if "title" not in evidence:
        out.append(
            RiskWarning(
                code="title_without_evidence",
                detail="no source excerpt was recorded for the title",
                field="title",
            )
        )
    if not opp.source.canonical_url.lower().startswith("https://"):
        out.append(
            RiskWarning(
                code="canonical_url_unsafe",
                detail="the origin link is not HTTPS, so the portal will not render it as a link",
                field="source.canonical_url",
            )
        )

    dated = [key for key in _DATE_KEYS if value_is_set(getattr(opp, key))]
    if not dated:
        out.append(
            RiskWarning(
                code="no_dates_stated",
                detail="the notice carries no publish, deadline or event date that this index read",
            )
        )
    for key in dated:
        precision = opp.date_precision.get(key, "unknown")
        if precision in {"month", "year", "unknown"}:
            out.append(
                RiskWarning(
                    code=f"coarse_{key}",
                    detail=f"{key} is stated only to {precision} precision",
                    field=key,
                )
            )
        if key not in evidence:
            out.append(
                RiskWarning(
                    code="date_without_evidence",
                    detail=f"{key} has no recorded excerpt to re-check",
                    field=key,
                )
            )

    reg, sub = (
        _day(getattr(opp, k)) if opp.date_precision.get(k) in {"date", "datetime"} else None
        for k in ("registration_deadline", "submission_deadline")
    )
    if reg and sub and sub < reg:
        out.append(
            RiskWarning(
                code="conflicting_deadlines",
                detail="submission closes before registration does, which the source cannot mean",
                field="submission_deadline",
            )
        )
    if (sub and sub < today) or (reg and not sub and reg < today):
        out.append(
            RiskWarning(
                code="deadline_passed",
                detail="the effective deadline has already gone by",
                field="submission_deadline" if sub else "registration_deadline",
            )
        )

    if opp.entry_fee.status == "unknown" and opp.entry_fee.note is None:
        out.append(
            RiskWarning(
                code="fee_not_stated",
                detail="the source does not say whether entry costs anything; not treated as free",
                field="entry_fee",
            )
        )
    if opp.entry_fee.status == "paid" and opp.entry_fee.amount is None:
        out.append(
            RiskWarning(
                code="conflicting_fee_statement",
                detail="a fee is stated as payable without an amount or an explanation",
                field="entry_fee",
            )
        )
    if opp.prize.amount is not None and "prize" not in evidence:
        out.append(
            RiskWarning(
                code="prize_without_evidence",
                detail="a prize amount is recorded without a quote",
                field="prize",
            )
        )
    if not opp.organizers:
        out.append(
            RiskWarning(
                code="organizer_absent",
                detail="the notice does not name its organiser in a labelled position",
                field="organizers",
            )
        )
    if not detail_fetched:
        out.append(
            RiskWarning(
                code="listing_only_record",
                detail="the detail page was not read, so fields come from the listing row alone",
            )
        )
    elif detail_fetched and len(opp.summary or "") < 40 and "summary" not in evidence:
        out.append(
            RiskWarning(
                code="detail_page_unreadable",
                detail="the detail page yielded too little text to extract from",
            )
        )
    return out


def blocking(warnings: list[RiskWarning]) -> list[RiskWarning]:
    return [w for w in warnings if w.code in BLOCKING]


def body_is_readable(text: str) -> bool:
    return len((text or "").strip()) >= MIN_BODY_CHARS


__all__ = ["BLOCKING", "MIN_BODY_CHARS", "blocking", "body_is_readable", "detect_risks"]
