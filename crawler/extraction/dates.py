"""Date parsing that refuses to invent precision.

Every returned value carries the precision the source actually stated. A notice
saying "2026年12月" yields a month-precision value, never a fabricated day; a
date given without a year yields ``None`` with ``reason="year_missing"``.

The formats below were chosen from what the approved sources really emit:
ISO, ``2026年12月11日24:00``, ``2026.04.07``, ``20261210``, ``Jan 19, 2027``,
``Jun 13 - 14, 2026``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from itertools import pairwise
from typing import Literal
from zoneinfo import ZoneInfo, available_timezones

Precision = Literal["datetime", "date", "month", "year", "unknown"]

_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
_YEAR_MIN, _YEAR_MAX = 1990, 2049


@dataclass(slots=True)
class ParsedDate:
    value: datetime | date | None = None
    precision: Precision = "unknown"
    raw: str = ""
    timezone: str | None = None
    reason: str | None = None
    note: str | None = None

    @property
    def ok(self) -> bool:
        return self.value is not None and self.precision != "unknown"

    def day(self) -> date | None:
        if self.value is None:
            return None
        return self.value.date() if isinstance(self.value, datetime) else self.value


@dataclass(slots=True)
class DateHit:
    parsed: ParsedDate
    label: str
    start: int
    end: int
    order: int = 0


_DATE_ONLY = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_DT_ISO = re.compile(
    r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:?\d{2})?"
)
_CN_DT = re.compile(
    r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]\s*(\d{1,2})\s*[:：]\s*(\d{2})(?:\s*[:：]\s*(\d{2}))?\s*(秒)?"
)
_CN_DATE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]")
_CN_MONTH = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月(初|中旬|中|底|末|下旬)?(?!\s*\d)")
_CN_YEAR = re.compile(r"(?<!\d)(\d{4})\s*年(底|中|初)?")
_EN_RANGE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?"
    r"\s*(?:-|–|—|~|through|to)\s*"
    r"(?:(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+)?(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.I,
)
_COMPACT = re.compile(r"(?<!\d)(20[0-4]\d)(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)")
_EN_MDY = re.compile(
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b",
    re.I,
)
_EN_DMY = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+(\d{4})\b",
    re.I,
)
_EN_MONTH_YEAR = re.compile(
    r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
    re.I,
)
_RANGE_SEP = re.compile(r"\s*(?:-|–|—|~|至|到|至多|through)\s*", re.I)
# "报名截止日期" — how far back a qualifier can sit in front of a label.
_QUALIFIER_LOOKBACK = 8

_OPEN_ENDED = re.compile(
    r"长期(有效|开放|报名)?|常态(报名|受理)|滚动(报名|受理)|不限时间|常年"
    r"|ongoing|no deadline|rolling",
    re.I,
)


def valid_zone(name: str | None) -> str | None:
    if not name:
        return None
    try:
        return name if name in available_timezones() or name == "UTC" else None
    except (OSError, ValueError):  # pragma: no cover - tzdata missing
        return None


def _zone(name: str | None) -> tzinfo | None:
    """IANA zone or numeric UTC offset. Unknown names yield ``None``, never UTC."""
    if not name:
        return None
    if name.upper() in {"UTC", "Z", "GMT"}:
        return UTC
    fixed = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", name)
    if fixed:
        if int(fixed.group(2)) > 23 or int(fixed.group(3)) > 59:
            return None
        delta = timedelta(hours=int(fixed.group(2)), minutes=int(fixed.group(3)))
        return timezone(-delta if fixed.group(1) == "-" else delta)
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError):
        return None


def source_day(now: datetime, name: str | None) -> date:
    zone = _zone(name)
    return now.astimezone(zone).date() if zone else now.date()


def _date_or_none(year: int, month: int, day: int) -> date | None:
    if not (_YEAR_MIN <= year <= _YEAR_MAX):
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _finish(
    day: date,
    hour: int,
    minute: int,
    second: int,
    offset: str | None,
    default_tz: str | None,
    raw: str,
):
    """Apply the timezone or step down to date precision. Never guess a zone."""
    if hour == 24 and minute == 0 and second == 0:
        return ParsedDate(
            day,
            "date",
            raw,
            valid_zone(default_tz),
            None,
            "stated as 24:00, kept as the day itself",
        )
    zone = _zone(offset) if offset else _zone(default_tz)
    if zone is None:
        if offset:
            return ParsedDate(None, "unknown", raw, None, "unsupported_offset", None)
        return ParsedDate(
            day,
            "date",
            raw,
            None,
            "timezone_unknown",
            "time stated but zone unknown, kept as a date",
        )
    try:
        moment = datetime(day.year, day.month, day.day, hour, minute, second, tzinfo=zone)
    except ValueError:
        return ParsedDate(None, "unknown", raw, None, "impossible_time", None)
    label = _offset_label(offset) or valid_zone(default_tz)
    return ParsedDate(moment, "datetime", raw, label, None, None)


def _offset_label(offset: str | None) -> str | None:
    if not offset:
        return None
    if offset.upper() == "Z":
        return "UTC"
    body = offset[1:].replace(":", "")
    if len(body) == 4:
        return f"{offset[0]}{body[:2]}:{body[2:]}"
    return offset


def parse_date_token(
    text: str, *, default_tz: str | None = None, allow_compact: bool = False
) -> ParsedDate:
    """Parse exactly one date expression. Returns precision ``unknown`` on failure."""
    from crawler.extraction.textnorm import nfkc

    raw = nfkc(text or "").strip()
    if not raw:
        return ParsedDate(None, "unknown", raw, None, "empty", None)

    if m := _DT_ISO.search(raw):
        day = _date_or_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return _finish(
            day,
            int(m.group(4)),
            int(m.group(5)),
            int(m.group(6) or 0),
            m.group(7),
            default_tz,
            m.group(0),
        )

    if m := _CN_DT.search(raw):
        day = _date_or_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return _finish(
            day,
            int(m.group(4)),
            int(m.group(5)),
            int(m.group(6) or 0),
            None,
            default_tz,
            m.group(0),
        )

    if m := _CN_DATE.search(raw):
        day = _date_or_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return ParsedDate(day, "date", raw, valid_zone(default_tz), None, None)

    if m := _DATE_ONLY.search(raw):
        day = _date_or_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return ParsedDate(day, "date", raw, valid_zone(default_tz), None, None)

    if m := _EN_MDY.search(raw):
        month = _MONTHS[m.group(1)[:3].lower()]
        day = _date_or_none(int(m.group(3)), month, int(m.group(2)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return ParsedDate(day, "date", raw, valid_zone(default_tz), None, None)

    if m := _EN_DMY.search(raw):
        month = _MONTHS[m.group(2)[:3].lower()]
        day = _date_or_none(int(m.group(3)), month, int(m.group(1)))
        if day is None:
            return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)
        return ParsedDate(day, "date", raw, valid_zone(default_tz), None, None)

    if m := _CN_MONTH.search(raw):
        if _YEAR_MIN <= int(m.group(1)) <= _YEAR_MAX and 1 <= int(m.group(2)) <= 12:
            modifier = m.group(3)
            return ParsedDate(
                date(int(m.group(1)), int(m.group(2)), 1),
                "month",
                raw,
                None,
                None,
                f"stated as {modifier} of month" if modifier else None,
            )

    if m := _EN_MONTH_YEAR.search(raw):
        month = _MONTHS[m.group(1)[:3].lower()]
        if _YEAR_MIN <= int(m.group(2)) <= _YEAR_MAX:
            return ParsedDate(date(int(m.group(2)), month, 1), "month", raw, None, None, None)

    if m := _CN_YEAR.search(raw):
        if _YEAR_MIN <= int(m.group(1)) <= _YEAR_MAX:
            return ParsedDate(date(int(m.group(1)), 1, 1), "year", raw, None, None, None)

    if allow_compact and (m := _COMPACT.search(raw)):
        day = _date_or_none(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if day is not None:
            return ParsedDate(day, "date", m.group(0), valid_zone(default_tz), None, None)
        return ParsedDate(None, "unknown", raw, None, "invalid_calendar", None)

    if _OPEN_ENDED.search(raw):
        return ParsedDate(None, "unknown", raw, None, "open_ended", "no fixed deadline stated")

    if re.search(r"(?<!\d)\d{1,2}\s*[月/.-]\s*\d{1,2}\s*[日号]?", raw):
        # "12月11日" or "12/11" is real information with no year. Inventing one
        # from the publish date would be a fabrication, so it stays unparsed.
        return ParsedDate(None, "unknown", raw, None, "year_missing", None)

    return ParsedDate(None, "unknown", raw, None, "no_date_found", None)


def scan_dates(
    text: str, *, default_tz: str | None = None, allow_compact: bool = False
) -> list[DateHit]:
    """All date-shaped spans in a document, in document order."""
    from crawler.extraction.textnorm import nfkc

    folded = nfkc(text or "")
    hits: list[DateHit] = []
    seen: set[int] = set()

    for label, pattern in (
        ("datetime", _DT_ISO),
        ("cn_datetime", _CN_DT),
        ("cn_date", _CN_DATE),
        ("iso_date", _DATE_ONLY),
        ("en_mdy", _EN_MDY),
        ("en_dmy", _EN_DMY),
        ("cn_month", _CN_MONTH),
        ("en_month_year", _EN_MONTH_YEAR),
        ("compact", _COMPACT if allow_compact else re.compile(r"(?!x)x")),
        ("cn_year", _CN_YEAR),
    ):
        for m in pattern.finditer(folded):
            if any(m.start() < e and m.end() > s for s, e in seen):
                continue
            parsed = parse_date_token(
                m.group(0), default_tz=default_tz, allow_compact=allow_compact
            )
            if not parsed.ok:
                continue
            seen.add((m.start(), m.end()))
            hits.append(DateHit(parsed, label, m.start(), m.end(), len(hits)))

    hits.sort(key=lambda h: (h.start, -len(h.parsed.raw)))
    return hits


def find_range(text: str, *, default_tz: str | None = None) -> tuple[ParsedDate, ParsedDate] | None:
    """``2026.04.07-2026.08.31`` or ``Jun 13 - 14, 2026`` -> (start, end)."""
    from crawler.extraction.textnorm import nfkc

    folded = nfkc(text or "")
    m = _EN_RANGE.search(folded)
    if m:
        year = int(m.group(5))
        start_month = _MONTHS[m.group(1)[:3].lower()]
        end_month = _MONTHS[m.group(3)[:3].lower()] if m.group(3) else start_month
        start_day, end_day = int(m.group(2)), int(m.group(4))
        start = _date_or_none(year, start_month, start_day)
        end = _date_or_none(year, end_month, end_day)
        if start and end and start <= end:
            span = m.group(0)
            return (
                ParsedDate(start, "date", span, valid_zone(default_tz), None, None),
                ParsedDate(end, "date", span, valid_zone(default_tz), None, None),
            )

    hits = scan_dates(text, default_tz=default_tz)
    for first, second in pairwise(hits):
        gap = text[first.end : second.start]
        if not gap.strip() or _RANGE_SEP.fullmatch(gap.strip()):
            if _comparable(first.parsed.value, second.parsed.value):
                return first.parsed, _with_year_from(first.parsed, second.parsed)
    return None


def _comparable(a, b) -> bool:
    if isinstance(a, datetime):
        a = a.date()
    if isinstance(b, datetime):
        b = b.date()
    return isinstance(a, date) and isinstance(b, date) and a <= b


def _with_year_from(context: ParsedDate, second: ParsedDate) -> ParsedDate:
    """``Jun 13 - 14, 2026``: the tail token is a bare day, inherit month and year."""
    if second.ok:
        return second
    base = context.value
    if isinstance(base, datetime):
        base = base.date()
    if base is None:
        return second
    day = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", (second.raw or "").strip())
    if not day:
        return second
    try:
        return ParsedDate(
            date(base.year, base.month, int(day.group(1))), "date", second.raw, None, None, None
        )
    except ValueError:
        return second


def find_labeled_date(
    text: str,
    labels: tuple[str, ...],
    *,
    default_tz: str | None = None,
    before: int = 0,
    after: int = 90,
    exclude: tuple[str, ...] = (),
) -> DateHit | None:
    """The first real date attached to one of ``labels``.

    Qualifier strings in ``exclude`` stop "报名截止日期" from being claimed by a
    generic "截止" label, which would confuse registration with submission.
    """
    from crawler.extraction.textnorm import nfkc

    folded = nfkc(text or "")
    ordered = sorted(labels, key=len, reverse=True)
    # A qualifier sits ahead of the label, so the exclusion window cannot depend
    # on ``before``, which is often 0.
    lookback = max(before, _QUALIFIER_LOOKBACK)
    for label in ordered:
        for m in re.finditer(re.escape(label), folded, re.I):
            # Only this line qualifies the label. A "报名" on the line above must
            # not disqualify "作品截稿日期" on the line below.
            window = m.start() - lookback
            line_start = folded.rfind("\n", 0, m.start()) + 1
            span_text = folded[max(max(window, line_start), 0) : m.start()]
            if re.search(
                r"(?:开票|发票|报销|退款|退费|住宿|签证|退款|证书|复议|申诉)\s*$", span_text
            ):
                continue
            if any(x in span_text for x in exclude):
                continue
            tail = folded[m.end() : m.end() + after]
            if re.match(r"\s*(后|前将|之后)", tail):
                continue
            tail = re.split(r"[。;；!?]|评审|颁奖|公示|获奖|活动时间", tail)[0]
            hit = _first_date_in(tail, m.end(), default_tz)
            if hit:
                return DateHit(hit[0], label, m.start(), hit[1], 0)
    return None


def _first_date_in(tail: str, offset: int, default_tz: str | None):
    hits = scan_dates(tail, default_tz=default_tz)
    if not hits:
        return None
    best = hits[0]
    return best.parsed, offset + best.end


def shift_to_end_of_period(parsed: ParsedDate) -> ParsedDate:
    """A month/year precision deadline is not a day; keep it coarse."""
    return parsed


def add_day(value: datetime | date, days: int = 1) -> datetime | date:
    return value + timedelta(days=days)


__all__ = [
    "DateHit",
    "ParsedDate",
    "Precision",
    "add_day",
    "find_labeled_date",
    "find_range",
    "parse_date_token",
    "scan_dates",
    "shift_to_end_of_period",
    "valid_zone",
]
