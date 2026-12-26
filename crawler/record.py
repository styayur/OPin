"""From one listing row plus one detail document to one Opportunity record.

Every populated field carries the URL it was read from and a bounded excerpt. A
value the source does not state is left ``None``/``unknown`` here; the rules that
turn silence into a fabricated answer are exactly the ones this file refuses to
implement.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime

from crawler.adapters.base import Entry, Parsed
from crawler.extraction.dates import (
    find_labeled_date,
    find_range,
    parse_date_token,
    scan_dates,
    source_day,
)
from crawler.extraction.fields import (
    classify_categories,
    extract_copyright,
    extract_eligibility,
    extract_fee,
    extract_organizations,
    extract_prize,
    extract_summary,
)
from crawler.extraction.textnorm import nfkc, normalize_title
from crawler.models.opportunity import (
    DATE_FIELDS,
    Eligibility,
    EntryFee,
    FieldEvidence,
    Opportunity,
    Organization,
    Prize,
    RiskWarning,
    SourceRef,
    Verification,
    strip_control,
)
from crawler.models.source import SourceSpec
from crawler.security.urls import is_clickable, normalize_url

# Registration gates participation, submission gates the work. Reading one as the
# other is the most common way an index lies about a deadline.
_REGISTRATION_LABELS = (
    "报名截止",
    "报名截止日期",
    "报名时间截止",
    "申请截止",
    "注册截止",
    "报名结束",
    "registration deadline",
    "application deadline",
    "apply by",
    "applications close",
    "register by",
)
_SUBMISSION_LABELS = (
    "作品提交截止",
    "投稿截止",
    "提交截止",
    "征集截止",
    "征稿截止",
    "征文截止",
    "来稿截止",
    "申报截止",
    "参评截止",
    "截稿时间",
    "截稿",
    "截稿日期",
    "递交截止",
    "submission deadline",
    "submissions due",
    "abstract deadline",
    "entries close",
    "closing date",
)
# "报名" in front of a bare "截止" means registration, not submission.
_SUBMIT_EXCLUDE = ("报名", "注册", "申请")
# A window stated as "open from X to Y" closes at Y. The label alone is not a
# deadline claim, so the sentence has to carry an end word before it is read as one.
_WINDOW_LABELS: dict[str, tuple[str, ...]] = {
    "submission_deadline": ("征稿时间", "征集时间", "投稿时间", "征文时间", "来稿时间"),
    "registration_deadline": ("报名时间", "申报时间", "申请时间"),
}
_END_MARKER = re.compile(r"(截至|截止|至|到|前|结束|截|through|until|by)", re.I)
_ANY_DEADLINE = re.compile(r"(截止|截稿|deadline|due|closing|ends? on)", re.I)
_TITLE_MAX = 300


class RecordError(ValueError):
    pass


def stable_id(source_id: str, canonical_url: str) -> str:
    """Content-addressed id: survives a retitled notice, changes when the URL does."""
    # A label, not a security boundary: nothing here is defended against collision.
    normalized = normalize_url(canonical_url).encode("utf-8")
    digest = hashlib.sha1(normalized, usedforsecurity=False).hexdigest()
    stem = re.sub(r"[^a-z0-9._-]", "-", source_id.lower())
    return f"{stem[:28]}-{digest[:16]}"


def _evidence(
    url: str, observed_at: datetime, excerpt: str | None, *, method: str = "regex"
) -> FieldEvidence:
    return FieldEvidence(
        source_url=url,
        observed_at=observed_at,
        excerpt=strip_control(excerpt or "")[:280] or None,
        method=method,
    )


def _date_pair(text: str, default_tz: str | None, *, compact: bool = False):
    """Parse one date string, returning ``(value, precision)`` or ``(None, None)``."""
    parsed = parse_date_token(text, default_tz=default_tz, allow_compact=compact)
    if not parsed.ok or parsed.value is None:
        return None, None
    return parsed.value, parsed.precision


def _deadline_labels(body: str, default_tz: str | None) -> dict[str, tuple]:
    """Split labelled deadlines, and keep bare ones as a note instead of a slot."""
    out: dict[str, tuple] = {}
    reg = find_labeled_date(body, _REGISTRATION_LABELS, default_tz=default_tz, before=20, after=60)
    sub = find_labeled_date(
        body,
        _SUBMISSION_LABELS,
        default_tz=default_tz,
        before=20,
        after=60,
        exclude=_SUBMIT_EXCLUDE,
    )
    if reg and reg.parsed.value is not None:
        out["registration_deadline"] = (reg.parsed.value, reg.parsed.precision, reg.parsed.raw)
    if sub and sub.parsed.value is not None:
        out["submission_deadline"] = (sub.parsed.value, sub.parsed.precision, sub.parsed.raw)
    return out


def derive_status(
    today: date,
    *,
    published: date | datetime | None,
    registration_deadline: date | datetime | None,
    submission_deadline: date | datetime | None,
    event_end: date | datetime | None,
    declared: str | None = None,
) -> str:
    """Page unreachable is not cancellation, and a past deadline is not a cancelled event."""
    word = (declared or "").strip().lower()
    if word in {"ended", "closed", "过期", "已结束", "completed"}:
        return "closed"
    if word in {"cancelled", "archived"}:
        return word
    cutoff = registration_deadline or submission_deadline
    if any(v and _day(v) < today for v in (cutoff, submission_deadline, event_end)):
        return "closed"
    if word in {"rolling", "长期有效", "滚动申请"}:
        return "rolling"
    if word in {"upcoming", "announcement"}:
        return "upcoming"
    if word in {"open", "ongoing", "in progress", "可报名", "进行中", "报名中"}:
        return "open"
    last = cutoff
    if last is not None:
        return "open" if _day(last) >= today else "closed"
    return "unknown"


def _day(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


def _latest(*values):
    present = [v for v in values if v is not None]
    return max(present, key=_day) if present else None


def build_record(
    spec: SourceSpec,
    entry: Entry,
    parsed: Parsed | None,
    *,
    fetched_at: datetime,
    health: str = "fresh",
    today: date | None = None,
) -> Opportunity:
    """Merge listing hints with the detail document; the detail document wins."""
    local_day = source_day(fetched_at, spec.timezone)
    today = today or local_day
    default_tz = spec.timezone
    document = parsed or Parsed(url=entry.url)
    body = nfkc(document.body or "")
    hints = {**entry.fields, **document.fields}
    if spec.id == "datafountain" and not entry.fields.get("date_range_quote"):
        hints.pop("date_range", None)

    title = (document.title or entry.title or "").strip()[:_TITLE_MAX]
    if not title:
        raise RecordError(f"{entry.url}: no title on the listing row or the detail page")
    title_url = document.url if document.title else (entry.listing_url or document.url)

    evidence: dict[str, FieldEvidence] = {}
    precision: dict[str, str] = {}
    values: dict[str, object] = {}

    published = _pick_published(entry, document, default_tz)
    published_value, published_precision, published_from = published
    if published_value is not None:
        values["published_at"] = published_value
        precision["published_at"] = published_precision
        evidence["published_at"] = _evidence(
            published_from, fetched_at, _raw_near(body, published_value, document, entry)
        )

    for name in ("registration_deadline", "submission_deadline"):
        from_card = _deadline_from_hints(hints, name, default_tz)
        found = (
            from_card
            or _deadline_from_labels(body, name, default_tz)
            or _deadline_from_window(body, name, default_tz)
        )
        if found is None:
            continue
        value, prec, raw, source_url = found
        # A card value was read on the listing page; a prose value on the detail page.
        source_url = source_url or (
            (entry.listing_url or document.url) if from_card else document.url
        )
        values[name] = value
        precision[name] = prec
        evidence[name] = _evidence(source_url, fetched_at, raw)

    # Multiple rounds without a clear replacement must not inherit the first cutoff.
    for field, labels in (
        ("registration_deadline", _REGISTRATION_LABELS),
        ("submission_deadline", _SUBMISSION_LABELS),
    ):
        if field not in values:
            continue
        claims = []
        for part in re.split(r"[。；;\n]", body):
            match = find_labeled_date(part, labels, default_tz=default_tz, before=24, after=44)
            if match and match.parsed.value:
                claims.append((match.parsed, part[match.start : match.end]))
                extension = re.match(
                    r"[\s，,]*(延期至|延长至|顺延至|extended to)\s*", part[match.end :], re.I
                )
                if extension:
                    tail = part[match.end + extension.end() :]
                    relative = re.match(r"(次年|翌年)(\d{1,2})月(\d{1,2})日", tail)
                    if relative:
                        year = match.parsed.value.year + 1
                        parsed_end = parse_date_token(
                            f"{year}年{relative[2]}月{relative[3]}日", default_tz=default_tz
                        )
                        if parsed_end.precision == "date":
                            claims.append((parsed_end, part[match.start :][:240]))
                            continue
                    dates = scan_dates(tail, default_tz=default_tz)
                    if not dates or dates[0].start >= 4:
                        evidence["deadline_conflict"] = _evidence(
                            document.url, fetched_at, part[match.start :]
                        )
                    if dates and dates[0].start < 4:
                        end = match.end + extension.end() + dates[0].end
                        claims.append((dates[0].parsed, part[match.start : end]))
        if len({c.value for c, _ in claims} | {values[field]}) > 1:
            last, quote = claims[-1]
            if re.search("延期至|延长至|顺延至|extended to", quote, re.I):
                values[field], precision[field] = last.value, last.precision
                evidence[field] = _evidence(document.url, fetched_at, quote)
            else:
                values["deadline_note"] = " / ".join(
                    [evidence[field].excerpt or ""] + [q for _, q in claims]
                )[:280]
                evidence["deadline_conflict"] = _evidence(
                    document.url, fetched_at, values["deadline_note"]
                )

    for raw_date in re.finditer(
        r"(?:截止|截稿|延期至|报名时间|征稿时间)[^。；\n]{0,18}?"
        r"(\d{4})[年./-](\d{1,2})[月./-](\d{1,2})(?!\d)",
        body,
    ):
        try:
            date(*map(int, raw_date.groups()))
        except ValueError:
            evidence["deadline_conflict"] = _evidence(document.url, fetched_at, raw_date[0])
    if "event_start" in hints or "date_range" in hints:
        _apply_range(hints, values, precision, evidence, fetched_at, default_tz, document, entry)

    from crawler.extraction.windows import audience, windows

    for key, value, quote in windows(spec.id, title, body, hints):
        if key in values and values[key] != value:
            evidence["deadline_conflict"] = _evidence(document.url, fetched_at, quote)
            continue
        values[key] = value
        precision[key] = "datetime" if isinstance(value, datetime) else "date"
        listing = quote.startswith("-1")
        evidence[key] = _evidence(entry.listing_url if listing else document.url, fetched_at, quote)
        if listing:
            values["deadline_note"] = "练习赛，列表显示的结束日期可能延长。"
    if (
        spec.id == "cie"
        and "作品申报时间为" in body
        and "registration_deadline" in values
        and "submission_deadline" not in values
    ):
        for mapping in (values, precision, evidence):
            mapping["submission_deadline"] = mapping.pop("registration_deadline")
    fee = extract_fee(body)
    values["entry_fee"] = fee.value if isinstance(fee.value, EntryFee) else EntryFee()
    if fee.state != "absent":
        evidence["entry_fee"] = fee.evidence(document.url, fetched_at)

    prize = extract_prize(body)
    values["prize"] = prize.value if isinstance(prize.value, Prize) else Prize()
    if prize.state != "absent" and prize.found:
        evidence["prize"] = prize.evidence(document.url, fetched_at)

    organizers, co_organizers, org_hit = extract_organizations(body)
    if organizers:
        values["organizers"] = organizers
        values["co_organizers"] = co_organizers
        if org_hit.found:
            evidence["organizers"] = org_hit.evidence(document.url, fetched_at)
    if (
        spec.id == "datafountain"
        and any(entry.listing_url in (url, url + "/") for url in spec.entry_urls)
        and (name := entry.fields.get("organizer"))
        and (quote := entry.fields.get("organizer_quote"))
        and re.fullmatch(r"organizer\s*[:：]\s*" + re.escape(name), quote, re.I)
    ):
        proof = _evidence(entry.listing_url, fetched_at, quote, method="selector")
        if organizers:
            if [normalize_title(org.name) for org in organizers] != [normalize_title(name)]:
                evidence["organizer_conflict"] = proof.model_copy(
                    update={"state": "conflicted", "conflict": True}
                )
        elif not document.fields.get("organizer") and not re.search(
            r"主办(?:单位|方)?\s*[:：]|\b(?:organizer\s*:|organized by\b)", body, re.I
        ):
            values["organizers"] = [Organization(name=name)]
            evidence["organizers"] = proof

    eligibility = extract_eligibility(body)
    values["eligibility"] = (
        eligibility.value if isinstance(eligibility.value, Eligibility) else Eligibility()
    )
    if eligibility.found and eligibility.state != "absent":
        evidence["eligibility"] = eligibility.evidence(document.url, fetched_at)

    if match := audience(body):
        values["eligibility"] = Eligibility(note=match[0])
        evidence["eligibility"] = _evidence(document.url, fetched_at, match[0])
    rights = extract_copyright(body)
    if rights.found and isinstance(rights.value, str):
        values["copyright_terms"] = rights.value
        evidence["copyright_terms"] = rights.evidence(document.url, fetched_at)

    categories = classify_categories(title, body)
    values["categories"] = categories.value or ["other"]
    if categories.found and categories.state != "absent":
        evidence["categories"] = categories.evidence(document.url, fetched_at)

    summary = extract_summary(body, meta=document.meta)
    if summary.found:
        values["summary"] = summary.value
        evidence["summary"] = summary.evidence(document.url, fetched_at)

    note = _deadline_note(body, values)
    if note and "deadline_note" not in values:
        values["deadline_note"] = note

    if default_tz:
        values["timezone"] = default_tz

    declared = hints.get("status", "")
    rolling = re.search(r"长期(?:有效|征集|接受投稿)|滚动申请|rolling applications", body, re.I)
    cancelled = re.search(
        r"(?:活动|赛事|大赛|征集|比赛)(?:已|正式|宣布)?取消|event cancelled",
        title + "\n" + body,
        re.I,
    )
    if withdrawn := re.search(
        r"本(?:次征集|公告|通知|次活动)(?:现已|已|正式)?撤回|this call has been withdrawn",
        body,
        re.I,
    ):
        declared = "archived"
        evidence["status"] = _evidence(document.url, fetched_at, withdrawn[0])
    if cancelled:
        declared = "cancelled"
        evidence["status"] = _evidence(document.url, fetched_at, cancelled[0])
    if "常态报名" in title and spec.id == "pku-iie" and not declared:
        declared = "rolling"
        evidence["status"] = _evidence(title_url, fetched_at, "常态报名")
    if rolling and not declared:
        declared = "rolling"
        evidence["status"] = _evidence(document.url, fetched_at, rolling[0])
    opening = find_labeled_date(
        body,
        ("报名开始时间", "报名开始", "报名时间", "申报时间", "registration opens"),
        default_tz=default_tz,
        after=40,
    )
    if (
        opening
        and opening.parsed.value
        and (
            opening.label not in {"报名时间", "申报时间"}
            or re.search(r"^\s*(?:至|到|[-—~])", body[opening.end : opening.end + 8])
        )
    ):
        values["registration_opens_at"] = opening.parsed.value
        precision["registration_opens_at"] = opening.parsed.precision
        evidence["registration_opens_at"] = _evidence(
            document.url, fetched_at, body[opening.start : opening.end]
        )

    if spec.adapter == "programme":
        key = "registration_deadline"
        if key not in values:
            raise RecordError("Missing application deadline")
        evidence[key] = _evidence(document.url, fetched_at, hints["quote"])
        if hints.get("listing_status"):
            for name in ("listing_status", "listing_period", "listing_kind", "listing_state"):
                evidence[name] = _evidence(document.url, fetched_at, hints[name], method="selector")
        values["categories"] = [hints["category"]]
        evidence["categories"] = _evidence(document.url, fetched_at, title)
        if hints.get("criteria"):
            values["eligibility"] = Eligibility(note=hints["criteria"])
            evidence["eligibility"] = _evidence(
                document.url, fetched_at, hints.get("criteria_quote") or hints["criteria"]
            )
        if hints.get("opens"):
            raw = hints["opens"]
            values["registration_opens_at"] = (
                datetime.fromisoformat(raw) if "T" in raw else date.fromisoformat(raw)
            )
            precision["registration_opens_at"] = "datetime" if "T" in raw else "date"
            evidence["registration_opens_at"] = _evidence(
                document.url, fetched_at, hints["start_quote"]
            )

    def precise(key):
        return values.get(key) if precision.get(key) in ("date", "datetime") else None

    mode = re.search(
        r"线上线下相结合|线上线下同步|全程线上|线上举办|线下举办|in-person only|fully online",
        body,
        re.I,
    )
    if hints.get("format", "").lower() in {"digital", "online", "in-person", "in person", "hybrid"}:
        evidence["format"] = _evidence(
            entry.listing_url or document.url, fetched_at, hints["format"]
        )
    elif mode:
        evidence["format"] = _evidence(document.url, fetched_at, mode[0])
    status = derive_status(
        today,
        published=published_value,
        registration_deadline=precise("registration_deadline"),
        submission_deadline=precise("submission_deadline"),
        event_end=precise("event_end"),
        declared=declared,
    )

    if status not in {"closed", "cancelled", "archived"}:
        coarse = [
            k
            for k in ("registration_deadline", "submission_deadline")
            if precision.get(k) in {"month", "year"}
        ]
        if any(
            str(values[k])[: 4 if precision[k] == "year" else 7]
            < today.isoformat()[: 4 if precision[k] == "year" else 7]
            for k in coarse
        ):
            status = "closed"
        elif precise("registration_opens_at") and _day(precise("registration_opens_at")) > today:
            status = "upcoming"
        elif any(
            precision.get(k) in ("month", "year")
            for k in ("registration_deadline", "submission_deadline")
        ):
            status = "unknown"
    cutoff = precise("registration_deadline") or precise("submission_deadline")
    if (
        status == "open"
        and isinstance(cutoff, datetime)
        and today == local_day
        and cutoff <= fetched_at
    ):
        status = "closed"
    if declared and "status" not in evidence:
        evidence["status"] = _evidence(entry.listing_url or document.url, fetched_at, declared)
    if (
        status == "open"
        and isinstance(values.get("registration_opens_at"), datetime)
        and today == local_day
        and values["registration_opens_at"] > fetched_at
    ):
        status = "upcoming"
    apply_url = hints.get("apply_url") or document.apply_url
    canonical = normalize_url(entry.url)
    source = SourceRef(
        source_id=spec.id,
        content_hash=hints.get("criteria_hash") if spec.id == "cern" else None,
        type=spec.source_type,
        canonical_url=canonical,
        application_url=apply_url if is_clickable(apply_url or "") else None,
        first_seen_at=fetched_at,
        last_seen_at=fetched_at,
        health=health,
    )
    evidence.setdefault(
        "title",
        _evidence(title_url, fetched_at, title, method="selector"),
    )

    payload = {
        "id": stable_id(spec.id, canonical),
        "title": strip_control(title),
        "title_norm": normalize_title(title)[:_TITLE_MAX],
        "status": status,
        "date_precision": {k: precision.get(k, "unknown") for k in DATE_FIELDS if k in precision},
        "source": source,
        "verification": Verification(
            source_grade=spec.expected_grade,
            field_evidence=evidence,
            warnings=[RiskWarning(code="source_declared_cancellation", detail=declared)]
            if status == "cancelled"
            else [],
            reviewed_at=fetched_at,
        ),
        "created_at": fetched_at,
        "updated_at": fetched_at,
        **values,
    }
    return Opportunity.model_validate(payload)


def _pick_published(entry: Entry, document: Parsed, default_tz: str | None):
    """A detail page's own publish marker beats a listing column, which may be a crawl date."""
    for raw, url in (
        (document.fields.get("published"), document.url),
        (entry.published, entry.listing_url or document.url),
    ):
        if not raw:
            continue
        value, prec = _date_pair(raw, default_tz)
        if value is not None:
            return value, prec, url
    return None, None, document.url


def _raw_near(body: str, value, document: Parsed, entry: Entry) -> str:
    text = strip_control(str(value))
    if text and text in body:
        index = body.index(text)
        return body[max(0, index - 40) : index + len(text) + 40]
    return document.fields.get("published") or entry.published or text


def _deadline_from_hints(hints: dict[str, str], name: str, default_tz: str | None):
    """A card that states its own deadline is stronger evidence than prose mining."""
    raw = hints.get(name)
    if not raw:
        return None
    value, prec = _date_pair(raw, default_tz)
    if value is None:
        return None
    return value, prec, raw, hints.get(f"{name}_url") or ""


def _deadline_from_labels(body: str, name: str, default_tz: str | None):
    labels = _REGISTRATION_LABELS if name == "registration_deadline" else _SUBMISSION_LABELS
    exclude = _SUBMIT_EXCLUDE if name == "submission_deadline" else ()
    hit = find_labeled_date(
        body, labels, default_tz=default_tz, before=24, after=80, exclude=exclude
    )
    if hit is None or hit.parsed.value is None:
        return None
    return hit.parsed.value, hit.parsed.precision, body[hit.start : hit.end], ""


def _deadline_from_window(body: str, name: str, default_tz: str | None):
    """Read "征稿时间：自即日起至 2026 年 12 月 5 日" as the closing date, not the opening one.

    Only the end word makes the window a deadline; without one the sentence is a
    duration and the slot stays empty.
    """
    labels = _WINDOW_LABELS.get(name, ())
    hit = find_labeled_date(body, labels, default_tz=default_tz, before=24, after=110)
    if hit is None:
        return None
    tail = re.split(r"[。;；]|评审|颁奖|公示", body[hit.start + len(hit.label) : hit.start + 110])[
        0
    ]
    marker = _END_MARKER.search(tail)
    if not marker:
        return None
    window = tail[: marker.end() + 32]
    span = find_range(window, default_tz=default_tz)
    closing = span[1] if span else None
    if not span:
        before = scan_dates(tail[: marker.start()], default_tz=default_tz)
        after = tail[marker.end() :].lstrip()
        if before and marker[0] in ("至", "到"):
            start = before[0].parsed.value
            short = re.match(r"(次年|翌年)?(\d{1,2})月(\d{1,2})日", after)
            if short and start:
                year = start.year + int(bool(short[1]) or int(short[2]) < start.month)
                after = f"{year}年{short[2]}月{short[3]}日"
            closing = parse_date_token(after[:24], default_tz=default_tz)
            if closing.precision not in {"date", "datetime"}:
                return None
        else:
            hits = scan_dates(window, default_tz=default_tz)
            closing = hits[0].parsed if hits else None
    if closing is None or closing.value is None:
        return None
    raw = (hit.label + " " + window).strip()
    return closing.value, closing.precision, raw[:280], ""


def _first_date(window: str, default_tz: str | None):
    for token in re.findall(r"(20\d{2})[年./-](\d{1,2})[月./-]?(\d{0,2})?", window):
        text = token[0] + "年" + token[1] + "月" + (token[2] + "日" if token[2] else "")
        parsed = parse_date_token(text, default_tz=default_tz)
        if parsed.ok and parsed.value is not None:
            return parsed
    return None


def _apply_range(hints, values, precision, evidence, fetched_at, default_tz, document, entry):
    raw = hints.get("date_range") or " – ".join(
        filter(None, (hints.get("event_start"), hints.get("event_end")))
    )
    if not raw:
        return
    origin = entry.listing_url or document.url
    span = find_range(raw, default_tz=default_tz)
    if quote := entry.fields.get("date_range_quote"):
        # A first matching pair is insufficient when the same card announces
        # an extension or several rounds. Retain the excerpt for review.
        day = r"\d{4}\.\d{1,2}\.\d{1,2}"
        if not span or not re.fullmatch(day + r"\s*[-–—~至]\s*" + day, nfkc(raw)):
            evidence["event_period"] = _evidence(
                origin, fetched_at, quote, method="selector"
            ).model_copy(update={"state": "needs_review"})
            return
    if span:
        for name, parsed in zip(("event_start", "event_end"), span, strict=False):
            if parsed.value is None:
                continue
            values[name] = parsed.value
            precision[name] = parsed.precision
            excerpt = hints.get("date_range_quote") or parsed.raw or raw
            evidence[name] = _evidence(origin, fetched_at, excerpt)
        return
    for name in ("event_start", "event_end"):
        if name in hints:
            value, prec = _date_pair(hints[name], default_tz, compact=True)
            if value is None:
                continue
            values[name] = value
            precision[name] = prec
            evidence[name] = _evidence(origin, fetched_at, hints[name])
            break


def _deadline_note(body: str, values: dict) -> str | None:
    """State a bare deadline verbatim when nothing says which gate it belongs to."""
    if "registration_deadline" in values or "submission_deadline" in values:
        return None
    for line in re.split(r"[\r\n]+", body or ""):
        if _ANY_DEADLINE.search(line) and re.search(r"(19|20)\d{2}", line):
            return strip_control(line)[:280]
    return None
