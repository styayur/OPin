"""Dates keep the precision the source stated and never invent the rest."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from crawler.extraction.dates import (
    find_labeled_date,
    find_range,
    parse_date_token,
    scan_dates,
)


@pytest.mark.parametrize(
    ("text", "value", "precision"),
    [
        ("2026-12-11", date(2026, 12, 11), "date"),
        ("2026.04.07", date(2026, 4, 7), "date"),
        ("2026/04/07", date(2026, 4, 7), "date"),
        ("2026年12月11日", date(2026, 12, 11), "date"),
        ("Dec 11, 2026", date(2026, 12, 11), "date"),
        ("11 Dec 2026", date(2026, 12, 11), "date"),
        ("2026年12月", date(2026, 12, 1), "month"),
        ("2027年1月底", date(2027, 1, 1), "month"),
        ("December 2026", date(2026, 12, 1), "month"),
        ("2026年", date(2026, 1, 1), "year"),
    ],
)
def test_stated_precision_is_preserved(text: str, value: date, precision: str) -> None:
    parsed = parse_date_token(text)
    assert parsed.ok
    assert parsed.day() == value
    assert parsed.precision == precision


def test_datetime_keeps_the_stated_offset() -> None:
    parsed = parse_date_token("2026年11月18日21:38", default_tz="Asia/Shanghai")
    assert parsed.precision == "datetime"
    assert parsed.value == datetime(2026, 11, 18, 21, 38, tzinfo=parsed.value.tzinfo)
    assert parsed.timezone == "Asia/Shanghai"


def test_zulu_and_numeric_offsets_are_distinct() -> None:
    assert parse_date_token("2026-03-01T09:00:00Z").timezone == "UTC"
    assert parse_date_token("2026-03-01T09:00:00+08:00").timezone == "+08:00"


def test_24_00_is_a_day_not_a_midnight() -> None:
    parsed = parse_date_token("2026年6月10日24:00", default_tz="Asia/Shanghai")
    assert parsed.precision == "date"
    assert parsed.value == date(2026, 6, 10)
    assert "24:00" in (parsed.note or "")


def test_no_year_is_never_borrowed_from_the_publish_date() -> None:
    parsed = parse_date_token("12月11日")
    assert parsed.value is None
    assert parsed.reason == "year_missing"


def test_open_ended_deadlines_stay_unparsed() -> None:
    for text in ("长期报名", "滚动受理", "rolling submissions, no deadline"):
        parsed = parse_date_token(text)
        assert parsed.value is None
        assert parsed.reason == "open_ended"


def test_impossible_calendar_dates_are_rejected() -> None:
    assert parse_date_token("2026-02-30").reason == "invalid_calendar"
    assert parse_date_token("2026-13-01").reason == "invalid_calendar"


def test_out_of_range_years_are_rejected() -> None:
    assert parse_date_token("1899-05-04").reason == "invalid_calendar"


def test_unknown_timezone_downgrades_to_a_date() -> None:
    parsed = parse_date_token("2026-03-01T09:00", default_tz="Mars/Olympus")
    assert parsed.precision == "date"
    assert parsed.reason == "timezone_unknown"


def test_compact_dates_need_an_explicit_permission() -> None:
    assert parse_date_token("20261210").reason in {"no_date_found", "year_missing"}
    assert parse_date_token("20261210", allow_compact=True).value == date(2026, 12, 10)


def test_scan_returns_document_order_without_overlap() -> None:
    text = "报名自2026年1月5日开启,截止2026年2月28日24:00。参考 2025 年方案。"
    hits = scan_dates(text)
    days = [h.parsed.day() for h in hits]
    assert days[0] == date(2026, 1, 5)
    assert days[1] == date(2026, 2, 28)
    assert [h.start for h in hits] == sorted(h.start for h in hits)


def test_ranges_pair_start_and_end() -> None:
    start, end = find_range("活动日期 2026.04.07-2026.08.31")
    assert (start.value, end.value) == (date(2026, 4, 7), date(2026, 8, 31))


def test_ranges_inherit_the_year_from_the_tail() -> None:
    start, end = find_range("Workshop Jun 13 - 14, 2026")
    assert (start.value, end.value) == (date(2026, 6, 13), date(2026, 6, 14))


def test_reversed_range_is_not_a_range() -> None:
    assert find_range("2026-08-31 至 2026-04-07") is None


def test_labeled_date_finds_the_attached_value() -> None:
    text = "一、报名截止时间：2026年3月31日17:00（北京时间）"
    hit = find_labeled_date(text, ("报名截止时间",), default_tz="Asia/Shanghai")
    assert hit is not None
    assert hit.parsed.day() == date(2026, 3, 31)


def test_generic_label_cannot_steal_a_specific_one() -> None:
    text = "报名截止日期2026年2月1日；投稿截止日期2026年3月1日。"
    hit = find_labeled_date(text, ("截止",), exclude=("报名",), default_tz="Asia/Shanghai")
    assert hit is not None
    assert hit.parsed.day() == date(2026, 3, 1)


def test_missing_label_yields_none() -> None:
    assert find_labeled_date("暂无时间安排", ("截止时间",)) is None
