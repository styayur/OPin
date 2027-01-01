"""The public portal: static HTML built from the validated records.

No framework, no build server, no runtime API. The generator writes one page per
opportunity plus the index, so GitHub Pages serves files and nothing else. Every
string that came from a fetched page goes through ``esc`` before it reaches HTML;
the only script on the site is a filter that runs over markup already in the page.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

from crawler.availability import LABELS, availability, cutoff_field, date_note
from crawler.brand import BRAND
from crawler.config import SOURCES_DIR
from crawler.contract import dataset_schema, quality_report
from crawler.extraction.dates import source_day
from crawler.facts import Fact
from crawler.models.opportunity import Opportunity
from crawler.publish import (
    build_dataset,
    build_ics,
    build_rss,
    build_status,
    order_for_feed,
    portal_record,
)
from crawler.sources import load_registry
from crawler.storage.db import Database, effective_deadline

MAX_CARDS = 400
_FEE_LABEL = {
    "free": "Free",
    "paid": "Paid",
    "not_applicable": "No entry fee",
    "unknown": "Fee not stated",
}
_WARN_LABEL = {
    "fee_not_stated": "The source does not say whether entry costs anything.",
    "no_dates_stated": "The notice carries no date this index could read.",
    "organizer_absent": "The organiser is not named in a labelled position.",
    "listing_only_record": "Only the listing row was read for this record.",
    "deadline_passed": "The stated deadline has already passed.",
}


def esc(value: Any) -> str:
    """Escape one text node. Fetched content never reaches HTML unescaped."""
    if value is None:
        return ""
    return escape(str(value), quote=True)


def _day(value: datetime | date | None) -> str:
    if value is None:
        return ""
    return value.date().isoformat() if isinstance(value, datetime) else value.isoformat()


def _stated(opp: Opportunity, field: str) -> str:
    """A date with the precision the source actually used, never a padded one."""
    value = getattr(opp, field, None)
    if value is None:
        return ""
    precision = opp.date_precision.get(field, "unknown")
    if precision == "datetime" and isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M %Z").strip()
    if precision == "month":
        return _day(value)[:7] + " (month only)"
    if precision == "year":
        return _day(value)[:4] + " (year only)"
    if precision == "unknown":
        return "Unknown"
    return _day(value)


def _deadline_text(opp: Opportunity) -> str:
    deadline, kind = (
        (opp.registration_deadline, "registration")
        if opp.registration_deadline
        else effective_deadline(opp)
    )
    if deadline is None:
        return "deadline not stated" if opp.status != "unknown" else "no date stated"
    label = "Submissions close" if kind == "submission" else "Registration closes"
    return f"{label} {_stated(opp, kind + '_deadline')}"


@dataclass(slots=True)
class Page:
    path: str
    html: str


def _shell(
    *,
    title: str,
    body: str,
    description: str,
    depth: int = 0,
    active: str = "index",
    extra_head: str = "",
) -> str:
    up = "../" * depth
    nav = [
        ("index", "Discover", f"{up}index.html"),
        ("open", "Calls to check", f"{up}open.html"),
        ("categories", "Categories", f"{up}categories.html"),
        ("method", "Information", f"{up}method.html"),
    ]
    links = "".join(
        f'<a href="{esc(href)}"{' aria-label="Information" title="Information"' if key == "method" else ""}{' aria-current="page"' if key == active else ""}>{esc(text)}</a>'
        for key, text, href in nav
    )
    return f"""<!doctype html>
<html lang="{esc(BRAND.language)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; object-src 'none'">
<meta name="referrer" content="no-referrer">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%220%200%2028%2028%22%20fill=%22%23086451%22%3E%3Cpath%20fill-rule=%22evenodd%22%20d=%22M2%2012a12%2012%200%201124%200c0%206-6%2011-12%2016C8%2023%202%2018%202%2012Zm6%200a6%206%200%201012%200%206%206%200%2000-12%200Z%22/%3E%3Ccircle%20cx=%2214%22%20cy=%2212%22%20r=%222.6%22/%3E%3C/svg%3E">
<meta name="robots" content="index, follow">
<meta name="description" content="{esc(description)}">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{up}assets/style.css?v={BRAND.version}">
<link rel="alternate" type="application/rss+xml" title="{esc(BRAND.product_name)} feed" href="{up}feed.xml">
<link title="Software license" rel="help" href="{esc(BRAND.repo_url)}/blob/main/LICENSE">
{extra_head}
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="site">
  <div class="brand">
    <a href="{up}index.html"><strong>OPin</strong></a>
    <span class="tag">Open Opportunity Index</span>
  </div>
  <nav aria-label="Sections">{links}</nav>
<div class="prefs"><button id="lang">简体中文</button>
<select id="theme" aria-label="Theme"><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></div>
</header>
<main id="content">
{body}
</main>
<footer class="site">
  <p>OPin · {esc(BRAND.release_name)} {esc(BRAND.version)} · <span>Check eligibility and dates at the source.</span></p>
  <p><a href="{esc(BRAND.repo_url)}">source</a> · <a href="{esc(BRAND.repo_url)}/security/policy">security policy</a> ·
  <a href="{up}data/opportunities.json">dataset (JSON)</a> · <a href="{up}feed.xml">RSS</a> ·
  <a href="{up}calendar.ics">calendar (ICS)</a> · Software / 代码 <a href="{esc(BRAND.repo_url)}/blob/main/LICENSE">{esc(BRAND.license_id)}</a></p>
  <p><a href="{esc(BRAND.repo_url)}/commits/main/docs/index.html">Web history</a> · <a href="{esc(BRAND.repo_url)}/releases">Releases / 发行</a> · <a href="{esc(BRAND.repo_url)}/blob/main/README.md#licence">Rights / 权利说明</a></p>
  <p>Notices retain publisher rights. 公告按原发布者条款使用。</p>
</footer>
<script src="{up}assets/locale.js?v={BRAND.version}" defer></script>
<script src="{up}assets/app.js?v={BRAND.version}" defer></script>
</body>
</html>
"""


def _key_date(o):
    field = cutoff_field(o)
    return _day(getattr(o, field)) if o.date_precision.get(field) in {"date", "datetime"} else ""


def _format(o):
    proof = o.verification.field_evidence.get("format")
    if not proof:
        return "unknown"
    text = (proof.excerpt or "").lower()
    if "线上线下" in text or "hybrid" in text:
        return "hybrid"
    return "online" if "线上" in text or "online" in text or "digital" in text else "offline"


def _save(o):
    return f'<button class="save" data-id="{esc(o.id)}" data-state="{esc(o.status)}|{esc(_key_date(o))}" aria-pressed="false">Save</button>'


@lru_cache(maxsize=1)
def _intervals():
    return {
        s.id: timedelta(hours=s.crawl_interval_hours) for s in load_registry().enabled_sources()
    }


def _freshness(o, info=None):
    checked = o.verification.reviewed_at
    if o.status in {"unknown", "archived"} and o.source.health == "unavailable":
        return '<span class="warn">Notice unavailable. Historical dates only. Current status unknown.</span>'
    if not checked:
        return '<span class="warn">No live verification</span>'
    stamp = checked.astimezone(UTC)
    expires = stamp + _intervals().get(o.source.source_id, timedelta())
    now = datetime.now(UTC)
    pending = (
        (not info["within_interval"] if info is not None else not stamp <= now < expires)
        or o.source.health != "fresh"
        or o.status == "unknown"
        or any(e.conflict for e in o.verification.field_evidence.values())
    )
    label = "Needs confirmation" if pending else "Source checked"
    return (
        f'<span class="{"warn" if pending else "hint"}" data-recheck="{expires.isoformat()}">'
        f'<span>{label}</span> <time datetime="{stamp.isoformat()}">'
        f"{stamp:%Y-%m-%d %H:%M} UTC</time></span>"
    )


def _badge(info):
    basis = info["basis"]
    style = "open" if info["verified_open"] else "unknown"
    if basis in {"expired", "closed", "ended", "withdrawn", "cancelled"}:
        style = "closed"
    elif basis in {"scheduled", "upcoming"}:
        style = "upcoming"
    return f'<span class="badge badge-{style}" data-basis="{basis}">{esc(LABELS[basis])}</span>'


def _context(o, info):
    note = date_note(o, cutoff_field(o))
    parts = [f'<span class="hint">{esc(note)}</span>'] if note else []
    if declaration := info["declaration"]:
        parts.append(
            '<span class="hint"><span>Source wording</span> '
            f"{esc(declaration['observed_at'][:10])} UTC · “{esc(declaration['text'])}”</span>"
        )
    return " ".join(parts)


@lru_cache(maxsize=1)
def _rules():
    facts = json.loads((SOURCES_DIR / "veritas.json").read_bytes())["facts"]
    return {f.item: f for raw in facts if (f := Fact.model_validate(raw)).field == "eligibility"}


def match_rule(opp):
    f = _rules().get(opp.id)
    if (
        not f
        or not f.rule
        or not f.verified
        or not f.valid_to
        or f.issues(f.verified)
        or f.url.rstrip("/") != opp.source.canonical_url.rstrip("/")
        or f.value != opp.eligibility.note
        or f.digest != opp.source.content_hash
        or opp.source.health != "fresh"
        or opp.status not in {"open", "rolling", "upcoming"}
        or any(p.conflict for p in opp.verification.field_evidence.values())
    ):
        return None
    return {
        "rule": f.rule.model_dump(mode="json", exclude_defaults=True),
        "verified": max(f.verified, f.valid_from or f.verified).isoformat(),
        "expires": f.expires.isoformat(),
        "until": f.valid_to.isoformat(),
    }


def _funding(opp: Opportunity, fallback: str) -> str:
    description = (opp.prize.description or "").strip()
    if description.endswith(("人民币", "$", "¥", "￥", "£", "€")):
        return "Check the original notice for the prize amount."
    return description or fallback


def _card(opp: Opportunity, *, now: datetime, depth: int = 0, hidden=False) -> str:
    up = "../" * depth
    info = availability(opp, now)
    org = ", ".join(o.name for o in opp.organizers) or "Organiser unknown"
    e = opp.eligibility
    participation = (
        " ".join(
            k
            for k, v in (("individual", e.individual_allowed), ("team", e.team_allowed))
            if v == "yes"
        )
        or "unknown"
    )
    cutoff = getattr(opp, cutoff_field(opp))
    attrs = {
        "rule": json.dumps(match_rule(opp), separators=(",", ":")),
        "newest": opp.source.first_seen_at.isoformat() if opp.source.first_seen_at else "",
        "confirmed": int(info["verified_open"]),
        "due": info["refresh_due_at"] or "",
        "cutoff": cutoff.isoformat() if isinstance(cutoff, datetime) else "",
        "status": opp.status,
        "basis": info["basis"],
        "source": opp.source.source_id,
        "category": " ".join(opp.categories),
        "deadline": _key_date(opp),
        "fee": opp.entry_fee.status,
        "format": _format(opp),
        "student": e.student_only,
        "entry": participation,
        "region": " ".join(e.regions) or "unknown",
        "text": " ".join([opp.title, org, e.note or "", opp.summary or ""]).lower(),
    }
    data = " ".join(f'data-{k}="{esc(v)}"' for k, v in attrs.items())
    cats = "".join(f'<span class="chip">{esc(c)}</span>' for c in opp.categories)
    return f"""<article class="card" {data} {"hidden" if hidden else ""}>
    <div class="meta">{_badge(info)}
    <strong class="cutoff">{esc(_deadline_text(opp))}</strong><span class="remaining"></span>{_freshness(opp, info)}</div>
    <div class="meta">{_context(opp, info)}</div>
    <h3><a href="{up}opportunity/{esc(opp.id)}/">{esc(opp.title)}</a></h3>
    <p class="sub"><a href="{esc(opp.source.canonical_url)}" rel="external nofollow noopener"><span>Original notice</span></a> · <a href="{up}source/{esc(opp.source.source_id)}/">{esc(org if opp.organizers else opp.source.source_id)}</a></p>
    <p class="sub"><span>{esc(e.note or "Eligibility unknown")}</span></p>
    <p class="sub"><span>{_FEE_LABEL[opp.entry_fee.status]}</span> · <span>{esc(_funding(opp, "Funding not stated"))}</span></p>
    <div class="bottom"><div>{cats}</div>{_save(opp)}</div></article>"""


def _list_page(
    title: str,
    records: list[Opportunity],
    *,
    now: datetime,
    intro: str,
    depth: int,
    active: str,
    description: str,
    filters: bool = False,
) -> Page:
    home = active == "index"

    def hidden(o):
        return home and o.status not in {"open", "rolling", "upcoming"}

    cards = "\n".join(_card(o, depth=depth, hidden=hidden(o), now=now) for o in records)
    controls = f'<form class="filters" data-home="{int(home)}"></form>' if filters else ""
    shown = sum(not hidden(o) for o in records)
    body = f"""<section>
<h1>{esc(title)}</h1>
<p class="lead">{intro}</p>
{controls}
<p class="count" aria-live="polite"><span id="visible">{shown}</span> <span>results</span></p>
<div id="results">
{cards}
</div><p id="empty" hidden>Nothing matched. Try fewer filters.</p>
</section>"""
    return Page(
        "", _shell(title=title, body=body, description=description, depth=depth, active=active)
    )


def detail_page(opp: Opportunity, *, depth: int = 2, now: datetime | None = None) -> Page:
    # The page lands at opportunity/<id>/index.html, two levels below the root.
    up = "../" * depth
    info = availability(opp, now or datetime.now(UTC))
    rows = []
    labels = (
        ("Published", "published_at"),
        ("Registration opens", "registration_opens_at"),
        ("Registration closes", "registration_deadline"),
        ("Submissions close", "submission_deadline"),
        ("Event starts", "event_start"),
        ("Event ends", "event_end"),
    )
    for label, field in labels:
        value = _stated(opp, field)
        if value:
            evidence = opp.verification.field_evidence.get(field)
            link = (
                f' <a class="src" href="{esc(evidence.source_url)}" rel="external nofollow noopener">source</a>'
                if evidence
                else ""
            )
            note = date_note(opp, field)
            context = f'<br><span class="hint">{esc(note)}</span>' if note else ""
            rows.append(f"<tr><th>{esc(label)}</th><td>{esc(value)}{link}{context}</td></tr>")
    if opp.deadline_note:
        rows.append(
            f"<tr><th>Deadline wording</th><td>“{esc(opp.deadline_note)}”"
            "<span class='hint'> Check what this deadline covers before using it.</span></td></tr>"
        )
    prize = opp.prize
    prize_text = _funding(opp, "not stated")
    if prize.amount is not None:
        basis = {
            "single_award": "per award",
            "total_pool": "total pool",
            "per_award_range": "range",
        }[prize.amount_basis]
        prize_text = f"{prize.amount:,.0f} {prize.currency or ''} ({basis})"
    fee = opp.entry_fee
    fee_text = _FEE_LABEL[fee.status]
    if fee.amount is not None:
        fee_text = f"{fee.amount:,.0f} {fee.currency or ''}"
    if fee.note:
        fee_text += f" — {fee.note}"
    rows.append(f"<tr><th>Entry fee</th><td>{esc(fee_text)}</td></tr>")
    rows.append(f"<tr><th>Prize</th><td>{esc(prize_text)}</td></tr>")
    rows.append(f"<tr><th>Categories</th><td>{esc(', '.join(opp.categories))}</td></tr>")
    orgs = " + ".join(f"{esc(o.name)} ({esc(o.role)})" for o in opp.organizers) or "not stated"
    rows.append(f"<tr><th>Organiser</th><td>{orgs}</td></tr>")
    if opp.copyright_terms:
        rows.append(f"<tr><th>Rights stated</th><td>{esc(opp.copyright_terms)}</td></tr>")

    evidence_rows = "".join(
        f"<tr><th>{esc(field)}</th><td>{esc(item.excerpt or 'See source')}"
        f"<br><a class='src' href='{esc(item.source_url)}' rel='external nofollow noopener'>{esc(item.source_url)}</a>"
        f"<br><span class='hint'><span>Observed</span> {esc(item.observed_at.isoformat() if item.observed_at else '—')}</span></td></tr>"
        for field, item in sorted(opp.verification.field_evidence.items())
    )
    warnings = "".join(
        f"<li><code>{esc(w.code)}</code> — <span>{esc(w.detail)}</span>"
        + (f" <span class='hint'>({esc(w.field)})</span>" if w.field else "")
        + "</li>"
        for w in opp.verification.warnings
    )
    alternates = "".join(
        f"<li><a href='{esc(a.canonical_url)}' rel='external nofollow noopener'>{esc(a.source_id)}</a>"
        f" <span class='hint'><span>First seen</span> {esc(str(a.first_seen_at or '—')[:10])}</span></li>"
        for a in opp.alternates
    )
    review = opp.verification.review_note
    if review == "all checks passed":
        review = "This record met the index rules. Check current availability with the organiser."
    unavailable = info["basis"] == "unavailable"
    action = (
        "Original notice · unavailable at last check"
        if unavailable
        else "Check details at the source"
    )
    css = "src" if unavailable else "cta"
    body = f"""<article class="detail">
  <p class="crumbs"><a href="{up}index.html">Discover</a> / {esc(opp.source.source_id)}</p>
  <h1>{esc(opp.title)}</h1>
  <p class="meta">{_badge(info)}
    <span class="grade"><span>Grade</span> {esc(opp.verification.source_grade)}</span>
    <span>{esc(_deadline_text(opp))}</span></p>
  <div class="meta">{_context(opp, info)} {_freshness(opp, info)}</div>
  {_save(opp)}
  <p><strong>Eligibility</strong> · <span>{esc(opp.eligibility.note or "Eligibility unknown")}</span></p>
  <p class="sub">{esc((opp.summary or "")[:220])}</p>
  <a href="calendar.ics">ICS</a>
  <p><a class="{css}" href="{esc(opp.source.canonical_url)}" rel="external nofollow noopener">{action}</a></p>
  <table class="fields">
{chr(10).join(rows)}
  </table>
  <details><summary>Evidence and limitations</summary><p><span>Grade</span> {esc(opp.verification.source_grade)} · <span>Source status at collection</span> <span>{esc(opp.source.health)}</span></p>
  <table class="fields">
{evidence_rows}
  </table>
  <h2>What a reader should doubt</h2>
  <ul class="warnings">{warnings or "<li>No risk flags were raised for this record.</li>"}</ul>
  <h2>Where else it appears</h2>
  <ul>{alternates or "<li>This index knows one origin.</li>"}</ul>
  <p class="hint">Record <code>{esc(opp.id)}</code> · <span>First seen</span> {esc(str(opp.source.first_seen_at or "—")[:16])}
    · <span>Last seen</span> {esc(str(opp.source.last_seen_at or "—")[:16])} · schema v{esc(opp.schema_version)}</p>
  <p class="hint"><span>Review note</span> · <span>{esc(review or "—")}</span></p></details>
</article>"""
    title = opp.title[:110] + " — " + BRAND.product_name
    return Page(
        "",
        _shell(
            title=title,
            body=body,
            description=(opp.summary or opp.title)[:160],
            depth=depth,
            active="",
        ),
    )


def build(
    db: Database, out_dir: Path, *, today: date | None = None, site_url: str = ""
) -> dict[str, Any]:
    """Write the portal and the open feeds. Returns what was published."""
    _intervals.cache_clear()
    _rules.cache_clear()
    now = datetime.now(UTC)
    override = today
    today = today or date.today()
    generated = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    now = now.replace(microsecond=0)
    records = order_for_feed(
        [portal_record(o) for o in db.iter_opportunities(publishable_only=True)], today=today
    )
    if not records:
        raise ValueError("Refusing to replace the portal with an empty dataset")
    prior_counts = {}
    prior = out_dir / "data" / "opportunities.json"
    if prior.exists():
        previous = json.loads(prior.read_text(encoding="utf-8"))
        prior_counts = previous["counts"]
        if len(records) * 2 < len(previous["items"]):
            raise ValueError("Unexpected loss of over half the dataset")
    if db.last_run() and db.get_meta("extraction_version") != "discovery":
        raise ValueError("Legacy database: rebuild in a fresh database before export")
    for o in records:
        # An extraction timestamp on its own is not proof of a completed live check.
        # Only downgrade the export copy, preserving the observation in storage.
        if o.source.last_verified_at is None and o.verification.reviewed_at is not None:
            o.verification.reviewed_at = None
            if o.status in {"open", "rolling", "upcoming"}:
                o.status = "unknown"
        local_day = override or source_day(now, o.timezone)
        if not db.is_publishable(o.id):
            raise ValueError("Quarantine and published flags disagree")
        if o.status not in {"closed", "cancelled", "archived"}:
            cutoff = o.registration_deadline or o.submission_deadline
            if cutoff and not _key_date(o):
                field = (
                    "registration_deadline" if o.registration_deadline else "submission_deadline"
                )
                n = 4 if o.date_precision[field] == "year" else 7
                o.status = "closed" if _day(cutoff)[:n] < local_day.isoformat()[:n] else "unknown"
            if (
                isinstance(cutoff, datetime)
                and (override is None or today == now.date())
                and cutoff <= now
            ):
                o.status = "closed"
            elif _key_date(o) and _key_date(o) < local_day.isoformat():
                o.status = "closed"
            elif (
                o.status == "upcoming"
                and o.registration_opens_at
                and (
                    not isinstance(o.registration_opens_at, datetime)
                    or o.registration_opens_at <= now
                )
                and _day(o.registration_opens_at) <= local_day.isoformat()
                and _key_date(o)
            ):
                o.status = "open"
    records.sort(key=lambda o: (_key_date(o) or "9999", o.id))
    by_source = _group(records, lambda o: o.source.source_id)
    by_cat = _group(records, lambda o: o.categories)
    live = [o for o in records if o.status in ("open", "upcoming", "rolling")]
    counts = {
        "publishable": len(records),
        "open_or_upcoming": len(live),
        "with_stated_deadline": sum(1 for o in records if effective_deadline(o)[0] is not None),
        "sources": len(by_source),
        "quarantined": len(list(db.quarantined())),
    }
    counts.update(
        {
            "registered": len(db.source_rows()),
            "verified_open": sum(availability(o, now)["verified_open"] for o in live),
            "organizers": sum(bool(o.organizers) for o in records),
            "exact_deadlines": sum(bool(_key_date(o)) for o in records),
            "eligibility": sum(bool(o.eligibility.note) for o in records),
            "open": sum(o.status == "open" for o in records),
        }
    )
    counts["change_since_prior"] = {
        k: v - prior_counts[k]
        for k, v in counts.items()
        if k in prior_counts and isinstance(prior_counts[k], int)
    }
    dataset = build_dataset(records, generated_at=generated, counts=counts)
    report = quality_report(json.loads(dataset))
    written, retired = render_pages(db, out_dir, records, now)

    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _atomic(data_dir / "retired.json", json.dumps(retired, indent=2))
    for uid in retired:
        _atomic(
            out_dir / "opportunity" / uid / "calendar.ics", build_ics([], generated_at=generated)
        )
    for cat, items in by_cat.items():
        folder = out_dir / "category" / cat
        _atomic(
            folder / "feed.xml",
            build_rss(items, site_url=site_url or BRAND.site_url, generated_at=generated),
        )
        _atomic(folder / "calendar.ics", build_ics(items, generated_at=generated))
    for o in records:
        _atomic(
            out_dir / "opportunity" / o.id / "calendar.ics", build_ics([o], generated_at=generated)
        )
    _atomic(data_dir / "schema.json", json.dumps(Opportunity.model_json_schema(), indent=2))
    ids = {o.id for o in records}
    changes = [
        {k: r[k] for k in ("opportunity_id", "kind", "field", "detected_at")}
        for r in db.recent_changes(500)
        if r["opportunity_id"] in ids
    ]
    history = data_dir / "changes.json"
    if history.exists():
        for event in json.loads(history.read_text(encoding="utf8")):
            if event.get("opportunity_id") in ids and event not in changes:
                changes.append(event)
    _atomic(history, json.dumps(changes[:500], indent=2))
    _atomic(data_dir / "opportunities.json", dataset)
    _atomic(data_dir / "dataset-v1-schema.json", json.dumps(dataset_schema(), indent=2))
    _atomic(data_dir / "quality.json", json.dumps(report, indent=2))
    _atomic(
        out_dir / "feed.xml",
        build_rss(records, site_url=site_url or BRAND.site_url, generated_at=generated),
    )
    _atomic(out_dir / "calendar.ics", build_ics(records, generated_at=generated))
    _atomic(
        data_dir / "status.json",
        build_status(
            generated_at=generated,
            run=_last_run(db),
            counts=counts,
            sources=_source_rows(db),
            warnings=_limits(counts),
        ),
    )
    return {"generated_at": generated, "pages": written, "records": len(records), "counts": counts}


def retired_page(uid: str) -> str:
    """Explain why OPin no longer lists an opportunity at its old address."""
    body = (
        '<h1>索引条目已撤回 · <span lang="en">Withdrawn from OPin</span></h1>'
        f"<p><code>{esc(uid)}</code></p>"
        "<p>这条旧记录未通过 OPin 复核。活动是否取消，请向主办方确认。</p>"
        '<p lang="en">This listing did not pass OPin’s review. '
        "The event may still go ahead. Check with the organiser.</p>"
        '<a href="../../index.html">返回发现页 · <span lang="en">Discover</span></a>'
    )
    return _shell(
        title="索引条目已撤回 · Withdrawn from OPin",
        body=body,
        description="This listing was removed from OPin. Check the event status with the organiser.",
        depth=2,
        active="",
    )


def render_pages(db, out_dir, records, now):
    """Render the classic interface from the same public rows and clock as the feeds."""
    by_source = _group(records, lambda o: o.source.source_id)
    by_cat = _group(records, lambda o: o.categories)
    live = [o for o in records if o.status in ("open", "upcoming", "rolling")]
    checked = max(
        (o.verification.reviewed_at for o in records if o.verification.reviewed_at), default=None
    )
    intro = (
        f"<b>{len(live)}</b> <span>calls to check</span> · "
        f"<span>Latest page check</span> {esc(str(checked or '—')[:16])} UTC"
        "<br><span>A future deadline alone does not confirm applications are open.</span>"
    )
    pages: list[tuple[str, Page]] = []
    pages.append(
        (
            "index.html",
            _list_page(
                "Discover opportunities",
                records,
                now=now,
                intro=intro,
                depth=0,
                active="index",
                description="Public calls, competitions and funding with links to original notices.",
                filters=True,
            ),
        )
    )
    pages.append(
        (
            "open.html",
            _list_page(
                "Calls to check",
                live,
                now=now,
                intro=intro,
                depth=0,
                active="open",
                description="Opportunities whose stated deadline has not passed.",
                filters=True,
            ),
        )
    )
    cat_lines = "".join(
        f'<li><a href="category/{esc(cat)}/">{esc(cat)}</a> <span class="hint">{len(items)}</span></li>'
        for cat, items in sorted(by_cat.items())
    )
    pages.append(
        (
            "categories.html",
            Page(
                "",
                _shell(
                    title="Categories",
                    body=f"<section><h1>Categories</h1><p class='lead'>Assigned from the wording of the notice itself.</p>"
                    f"<ul class='list'>{cat_lines}</ul></section>",
                    description="Browse by category.",
                    active="categories",
                ),
            ),
        )
    )
    pages.append(
        (
            "method.html",
            Page(
                "",
                _shell(
                    title="Data status",
                    body=_method(db),
                    description="Method, sources and limits.",
                    active="method",
                ),
            ),
        )
    )
    for cat, items in by_cat.items():
        path = f"category/{cat}/index.html"
        pages.append(
            (
                path,
                _list_page(
                    f"Category: {cat}",
                    items,
                    now=now,
                    intro=f'{len(items)} · <a href="feed.xml">RSS</a> · <a href="calendar.ics">ICS</a>',
                    depth=_depth(path),
                    active="categories",
                    description=f"{BRAND.product_name} notices tagged {cat}.",
                    filters=True,
                ),
            )
        )
    for source, items in by_source.items():
        path = f"source/{source}/index.html"
        pages.append(
            (
                path,
                _list_page(
                    f"Source: {source}",
                    items,
                    now=now,
                    intro="<span>All records from this source, including past events.</span>",
                    depth=_depth(path),
                    active="",
                    description=f"{BRAND.product_name} notices from {source}.",
                    filters=True,
                ),
            )
        )
    for opp in records:
        path = f"opportunity/{opp.id}/index.html"
        pages.append((path, detail_page(opp, depth=_depth(path), now=now)))

    from crawler.legacy import EVENTS, RETIRED

    retired = (
        sorted(set(RETIRED) - {o.id for o in records})
        if any(o.id in EVENTS for o in records)
        else []
    )
    if retired:
        for group, names in (
            (
                "category",
                {"ai_competition", "academic_competition", "engineering_competition"}
                - by_cat.keys(),
            ),
            ("source", {"datafountain"} - by_source.keys()),
        ):
            for name in sorted(names):
                path = f"{group}/{name}/index.html"
                pages.append(
                    (
                        path,
                        _list_page(
                            name,
                            [],
                            now=now,
                            intro="暂无可核验记录 · No verified records",
                            depth=2,
                            active="",
                            description="No current records",
                        ),
                    )
                )
    for uid in retired:
        path = f"opportunity/{uid}/index.html"
        pages.append((path, Page(path, retired_page(uid))))
    # Every page is rendered above before anything touches disk, so clearing the
    # generated folders here cannot publish a half-built portal: an exception in
    # rendering leaves the previous snapshot in place untouched.
    _prune_generated(out_dir, {Path(p) for p, _ in pages})
    written = 0
    for path, page in pages:
        target = out_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        body = page.html
        _atomic(target, body)
        written += 1

    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    _copy_asset(assets / "style.css", "style.css")
    _copy_asset(assets / "locale.js", "locale.js")
    _copy_asset(assets / "app.js", "app.js")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return written, retired


def _depth(path: str) -> int:
    """Levels below the site root, so "../" prefixes match where the file lands."""
    return len(Path(path).parent.parts)


def _prune_generated(out_dir: Path, keep: set[Path]) -> None:
    """Drop pages from an earlier export that no longer have a record behind them.

    Only paths this builder owns are considered, so a hand-written file such as
    docs/source-research.md is never at risk.
    """
    owned_dirs = (out_dir / "opportunity", out_dir / "category", out_dir / "source")
    owned_files = {
        out_dir / name for name in ("index.html", "open.html", "categories.html", "method.html")
    }
    for root in owned_dirs:
        for feed in ("calendar.ics", "feed.xml"):
            for file in root.glob("*/" + feed):
                if (file.parent / "index.html").relative_to(out_dir) not in keep:
                    file.unlink()
        if not root.exists():
            continue
        for stale in sorted(root.rglob("*.html"), reverse=True):
            if stale.relative_to(out_dir) not in keep:
                stale.unlink()
        for empty in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
            if not any(empty.iterdir()):
                empty.rmdir()
        if not any(root.iterdir()):
            root.rmdir()
    for stale in owned_files:
        if stale.exists() and stale not in keep:
            stale.unlink()


def _group(records: list[Opportunity], key) -> dict[str, list[Opportunity]]:
    out: dict[str, list[Opportunity]] = {}
    for opp in records:
        for name in _as_list(key(opp)):
            out.setdefault(name, []).append(opp)
    return out


def _as_list(value) -> list[str]:
    return value if isinstance(value, list) else [value]


def _atomic(path: Path, content: str) -> None:
    from crawler.publish import write_atomic

    write_atomic(path, content)


def _copy_asset(target: Path, name: str) -> None:
    source = Path(__file__).resolve().parent / "static" / name
    _atomic(target, source.read_text(encoding="utf-8"))


def _last_run(db: Database) -> dict[str, Any]:
    row = db.last_run()
    return {
        **({k: row[k] for k in row.keys() if k != "notes"} if row else {}),
        "status": "partial"
        if row and row["status"] == "ok" and row["rejected"]
        else row["status"]
        if row
        else "unknown",
        "last_live_at": db.get_meta("last_live_at"),
        "last_replay_at": db.get_meta("last_replay_at"),
        "published_at": None,
    }


def _source_rows(db: Database) -> list[dict[str, Any]]:
    errors = db.document_errors()
    return [
        {
            "id": r["id"],
            "health": r["health"],
            "grade": r["grade"],
            "review_status": r["review_status"],
            "last_run_at": r["last_run_at"],
            "consecutive_failures": r["consecutive_failures"],
            "last_error": errors.get(r["id"]) or ("source_failure" if r["last_error"] else None),
        }
        for r in db.source_rows()
    ]


def _limits(counts: dict[str, Any]) -> list[str]:
    return [
        "Open is a search filter. Verified open requires a matching source declaration "
        "within its refresh interval. See each record's quality entry for the evidence.",
        f"{counts['publishable'] - counts['with_stated_deadline']} records have no extracted deadline; "
        "they stay undated rather than receiving an invented cutoff.",
        "GitHub Pages cannot send the security headers this project documents; the portal ships them as "
        "<meta> tags where the platform honours them, and frame protection relies on the origin's own policy.",
        "Legacy observations used a development tunnel. Five new programme sources were checked "
        "directly on GitHub Ubuntu. Offline rows have no verification timestamp.",
        "Sites that need JavaScript to list their notices are marked "
        "unsupported rather than scraped around.",
    ]


def _method(db: Database) -> str:
    rows = "".join(
        f"<tr><td>{esc(r['id'])}</td><td>{esc(r['grade'])}</td><td>{esc(r['health'])}</td><td>{esc(r['last_error'] or '—')}</td></tr>"
        for r in _source_rows(db)
    )
    return f"""<section><h1>Data status</h1>
<p><a href="data/status.json">Status JSON</a> · <a href="data/changes.json">Changes</a> · <a href="data/schema.json">Schema</a></p>
<div id="metrics"></div>
<p>A future deadline alone does not confirm applications are open.</p>
<p>The index may use a default time zone. For dates without a time, check the notice for the exact cutoff.</p>
<table class="fields"><thead><tr><th>Source</th><th>Grade</th><th>Health</th><th>Error</th></tr></thead><tbody>{rows}</tbody></table>
<p>Offline replay never verifies an announcement. Unknown fees may apply.</p>
<p>Rules extract short quotes. Check the original notice for changes.</p></section>"""


__all__ = [
    "MAX_CARDS",
    "Page",
    "build",
    "build_dataset",
    "build_status",
    "detail_page",
    "esc",
]
