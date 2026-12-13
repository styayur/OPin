"""The public portal: static HTML built from the validated records.

No framework, no build server, no runtime API. The generator writes one page per
opportunity plus the index, so GitHub Pages serves files and nothing else. Every
string that came from a fetched page goes through ``esc`` before it reaches HTML;
the only script on the site is a filter that runs over markup already in the page.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from html import escape
from pathlib import Path
from typing import Any

from crawler.brand import BRAND
from crawler.models.opportunity import Opportunity
from crawler.publish import build_dataset, build_ics, build_rss, build_status, order_for_feed
from crawler.storage.db import Database, effective_deadline

MAX_CARDS = 400
_STATUS_LABEL = {
    "open": "Open",
    "upcoming": "Announced",
    "closed": "Closed",
    "cancelled": "Cancelled",
    "unknown": "Status not stated",
}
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
        return _day(value) + " (precision not stated)"
    return _day(value)


def _deadline_text(opp: Opportunity) -> str:
    deadline, kind = effective_deadline(opp)
    if deadline is None:
        return "deadline not stated" if opp.status != "unknown" else "no date stated"
    label = "Submissions close" if kind == "submission" else "Registration closes"
    return f"{label} {_day(deadline)}"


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
        ("index", "All notices", f"{up}index.html"),
        ("open", "Open now", f"{up}open.html"),
        ("categories", "Categories", f"{up}categories.html"),
        ("method", "How this is built", f"{up}method.html"),
    ]
    links = "".join(
        f'<a href="{esc(href)}"{' aria-current="page"' if key == active else ""}>{esc(text)}</a>'
        for key, text, href in nav
    )
    return f"""<!doctype html>
<html lang="{esc(BRAND.language)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; object-src 'none'">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="index, follow">
<meta name="description" content="{esc(description)}">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{up}assets/style.css">
<link rel="alternate" type="application/rss+xml" title="{esc(BRAND.product_name)} feed" href="{up}feed.xml">
<link rel="license" href="{esc(BRAND.repo_url)}/blob/main/LICENSE">
{extra_head}
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header class="site">
  <div class="brand">
    <a href="{up}index.html"><strong>{esc(BRAND.product_name)}</strong></a>
    <span class="tag">{esc(BRAND.tagline)}</span>
  </div>
  <nav aria-label="Sections">{links}</nav>
</header>
<main id="content">
{body}
</main>
<footer class="site">
  <p>Every field links back to the sentence it came from. Values the source does not state
  stay empty — an unstated fee is never shown as free.</p>
  <p><a href="{esc(BRAND.repo_url)}">source</a> · <a href="{esc(BRAND.repo_url)}/security/policy">security policy</a> ·
  <a href="{up}data/opportunities.json">dataset (JSON)</a> · <a href="{up}feed.xml">RSS</a> ·
  <a href="{up}calendar.ics">calendar (ICS)</a> · {esc(BRAND.license_id)}</p>
</footer>
<script src="{up}assets/app.js" defer></script>
</body>
</html>
"""


def _card(opp: Opportunity, *, depth: int = 0) -> str:
    up = "../" * depth
    organizers = ", ".join(o.name for o in opp.organizers) or "organiser not stated"
    cats = " ".join(f'<span class="chip">{esc(c)}</span>' for c in opp.categories)
    warning = ""
    if opp.verification.warnings:
        codes = {w.code for w in opp.verification.warnings}
        note = next((_WARN_LABEL[c] for c in codes if c in _WARN_LABEL), "")
        if note:
            warning = f'<p class="warn">{esc(note)}</p>'
    return f"""<article class="card" data-status="{esc(opp.status)}" data-source="{esc(opp.source.source_id)}"
  data-cats="{esc(" ".join(opp.categories))}" data-deadline="{esc(_day(effective_deadline(opp)[0]))}"
  data-text="{esc((opp.title + " " + organizers + " " + (opp.summary or "")).lower())}">
  <h3><a href="{up}opportunity/{esc(opp.id)}/">{esc(opp.title)}</a></h3>
  <p class="meta">
    <span class="badge {_esc_class(opp.status)}">{esc(_STATUS_LABEL[opp.status])}</span>
    <span class="grade">grade {esc(opp.verification.source_grade)}</span>
    <span>{esc(_deadline_text(opp))}</span>
  </p>
  <p class="sub">{esc(organizers)} · <a href="{up}source/{esc(opp.source.source_id)}/">{esc(opp.source.source_id)}</a>
    · {_FEE_LABEL[opp.entry_fee.status]}</p>
  <p class="sum">{esc((opp.summary or "")[:220])}</p>
  <p class="cats">{cats}</p>
  {warning}
</article>"""


def _esc_class(value: str) -> str:
    return "".join(ch for ch in value if ch.isalnum())


def _list_page(
    title: str,
    records: list[Opportunity],
    *,
    intro: str,
    depth: int,
    active: str,
    description: str,
    filters: bool = False,
) -> Page:
    cards = "\n".join(_card(o, depth=depth) for o in records[:MAX_CARDS])
    controls = ""
    if filters:
        controls = """<div class="tools">
  <label>Search <input type="search" id="q" placeholder="title, organiser, summary"></label>
  <label>Status <select id="status">
    <option value="">any</option><option value="open">open</option>
    <option value="upcoming">announced</option><option value="closed">closed</option>
    <option value="unknown">not stated</option></select></label>
  <label>Sort <select id="sort">
    <option value="deadline">deadline</option><option value="title">title</option>
    <option value="source">source</option></select></label>
</div>"""
    shown = len(records)
    body = f"""<section>
<h1>{esc(title)}</h1>
<p class="lead">{intro}</p>
{controls}
<p class="count" aria-live="polite"><span id="visible">{shown}</span> record(s) listed.</p>
<div id="results">
{cards or '<p class="empty">Nothing matched.</p>'}
</div>
</section>"""
    return Page(
        "", _shell(title=title, body=body, description=description, depth=depth, active=active)
    )


def detail_page(opp: Opportunity, *, depth: int = 2) -> Page:
    # The page lands at opportunity/<id>/index.html, two levels below the root.
    up = "../" * depth
    rows = []
    labels = (
        ("Published", "published_at"),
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
            rows.append(f"<tr><th>{esc(label)}</th><td>{esc(value)}{link}</td></tr>")
    if opp.deadline_note:
        rows.append(
            f"<tr><th>Deadline wording</th><td>“{esc(opp.deadline_note)}”"
            "<span class='hint'> — the source does not say which gate this closes.</span></td></tr>"
        )
    prize = opp.prize
    prize_text = prize.description or "not stated"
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
        f"<tr><th>{esc(field)}</th><td>{esc(item.excerpt or '(no excerpt)')}"
        f"<br><a class='src' href='{esc(item.source_url)}' rel='external nofollow noopener'>{esc(item.source_url)}</a>"
        f"<br><span class='hint'>{esc(item.method)} · observed {esc(str(item.observed_at)[:16])}</span></td></tr>"
        for field, item in sorted(opp.verification.field_evidence.items())
    )
    warnings = "".join(
        f"<li><code>{esc(w.code)}</code> — {esc(w.detail)}"
        + (f" <span class='hint'>({esc(w.field)})</span>" if w.field else "")
        + "</li>"
        for w in opp.verification.warnings
    )
    alternates = "".join(
        f"<li><a href='{esc(a.canonical_url)}' rel='external nofollow noopener'>{esc(a.source_id)}</a>"
        f" <span class='hint'>seen {esc(str(a.first_seen_at)[:10])}</span></li>"
        for a in opp.alternates
    )
    app = (
        f"<li><a href='{esc(opp.source.application_url)}' rel='external nofollow noopener'>apply</a></li>"
        if opp.source.application_url
        else ""
    )
    body = f"""<article class="detail">
  <p class="crumbs"><a href="{up}index.html">All notices</a> / {esc(opp.source.source_id)}</p>
  <h1>{esc(opp.title)}</h1>
  <p class="meta"><span class="badge {_esc_class(opp.status)}">{esc(_STATUS_LABEL[opp.status])}</span>
    <span class="grade">grade {esc(opp.verification.source_grade)}</span>
    <span>{esc(_deadline_text(opp))}</span></p>
  <p class="sub">{esc((opp.summary or "")[:400])}</p>
  <p><a class="cta" href="{esc(opp.source.canonical_url)}" rel="external nofollow noopener">Read the notice at the source</a></p>
  <table class="fields">
{chr(10).join(rows)}
  </table>
  <h2>What the source says</h2>
  <table class="fields">
{evidence_rows}
  </table>
  <h2>What a reader should doubt</h2>
  <ul class="warnings">{warnings or "<li>No risk flags were raised for this record.</li>"}</ul>
  <h2>Where else it appears</h2>
  <ul>{alternates or app or "<li>This index knows one origin.</li>"}</ul>
  <p class="hint">Record <code>{esc(opp.id)}</code> · first seen {esc(str(opp.source.first_seen_at)[:16])}
    · last seen {esc(str(opp.source.last_seen_at)[:16])} · schema v{esc(opp.schema_version)}</p>
  <p class="hint">Review note: {esc(opp.verification.review_note or "all checks passed")}</p>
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
    today = today or date.today()
    generated = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    records = order_for_feed(list(db.iter_opportunities(publishable_only=True)), today=today)
    by_source = _group(records, lambda o: o.source.source_id)
    by_cat = _group(records, lambda o: o.categories[0] if o.categories else "other")
    live = [o for o in records if o.status in ("open", "upcoming")]
    counts = {
        "publishable": len(records),
        "open_or_upcoming": len(live),
        "with_stated_deadline": sum(1 for o in records if effective_deadline(o)[0] is not None),
        "sources": len(by_source),
        "quarantined": len(list(db.quarantined())),
    }
    intro = (
        f"{counts['publishable']} notices from {counts['sources']} approved sources. "
        f"{counts['with_stated_deadline']} carry a deadline this index could read; the rest say "
        "nothing the index will invent. "
        f"{counts['quarantined']} records were held back by the publication gate."
    )

    pages: list[tuple[str, Page]] = []
    pages.append(
        (
            "index.html",
            _list_page(
                BRAND.product_name,
                records,
                intro=intro,
                depth=0,
                active="index",
                description="Public calls, competitions and funding with the source sentence attached.",
                filters=True,
            ),
        )
    )
    pages.append(
        (
            "open.html",
            _list_page(
                "Open now",
                live,
                intro=(
                    f"{len(live)} notices are open or announced as of {today.isoformat()}. "
                    "A record disappears here when its stated deadline passes; the notice stays in the index."
                ),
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
                    title="How this is built",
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
                    intro=f"{len(items)} records classified as <code>{esc(cat)}</code>.",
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
                    intro=f"{len(items)} records from this source. The registry entry explains the review.",
                    depth=_depth(path),
                    active="",
                    description=f"{BRAND.product_name} notices from {source}.",
                    filters=True,
                ),
            )
        )
    for opp in records:
        path = f"opportunity/{opp.id}/index.html"
        pages.append((path, detail_page(opp, depth=_depth(path))))

    # Every page is rendered above before anything touches disk, so clearing the
    # generated folders here cannot publish a half-built portal: an exception in
    # rendering leaves the previous snapshot in place untouched.
    _prune_generated(out_dir, {Path(p) for p, _ in pages})
    written = 0
    for path, page in pages:
        target = out_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        body = page.html
        target.write_text(body, encoding="utf-8")
        written += 1

    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _atomic(
        data_dir / "opportunities.json",
        build_dataset(records, generated_at=generated, counts=counts),
    )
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
    assets = out_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    _copy_asset(assets / "style.css", "style.css")
    _copy_asset(assets / "app.js", "app.js")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    return {"generated_at": generated, "pages": written, "records": len(records), "counts": counts}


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
        if not root.exists():
            continue
        for stale in sorted(root.rglob("*.html"), reverse=True):
            if stale not in keep:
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
    target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")


def _last_run(db: Database) -> dict[str, Any]:
    row = db.last_run()
    return {k: row[k] for k in row.keys()} if row else {}


def _source_rows(db: Database) -> list[dict[str, Any]]:
    return [
        {
            "id": r["id"],
            "health": r["health"],
            "grade": r["grade"],
            "review_status": r["review_status"],
            "last_run_at": r["last_run_at"],
            "consecutive_failures": r["consecutive_failures"],
            "last_error": r["last_error"],
        }
        for r in db.source_rows()
    ]


def _limits(counts: dict[str, Any]) -> list[str]:
    return [
        f"{counts['publishable'] - counts['with_stated_deadline']} publishable records state no deadline; "
        "they stay undated rather than receiving an invented cutoff.",
        "GitHub Pages cannot send the security headers this project documents; the portal ships them as "
        "<meta> tags where the platform honours them, and frame protection relies on the origin's own policy.",
        "Egress protection is host allowlisting plus TLS plus a resolver check; on this development "
        "machine a fake-IP tunnel narrows the IP-range defence, which is declared in sources/egress.json.",
        "Six source families are covered. Sites that need JavaScript to list their notices are marked "
        "unsupported rather than scraped around.",
    ]


def _method(db: Database) -> str:
    rows = "".join(
        f"<tr><td><a href='source/{esc(r['id'])}/'>{esc(r['id'])}</a></td>"
        f"<td>{esc(r['grade'])}</td><td>{esc(r['health'])}</td><td>{esc(r['review_status'])}</td></tr>"
        for r in _source_rows(db)
    )
    body = f"""<section>
<h1>How this is built</h1>
<p class="lead">A crawler reads the notice, a schema refuses to guess, and a gate decides what may be
published. Nothing here is generated by a model.</p>
<h2>Provenance</h2>
<p>Each field stores the URL it was read from and a short quote from that page. A record whose title has no
quote is quarantined instead of published, so the index cannot present a paraphrase as a source statement.</p>
<h2>What silence means</h2>
<p>An unstated fee is <em>not stated</em>, never “free”. A total prize pool is never shown as a single award.
A registration deadline is never used as a submission deadline. A page that fails to load does not cancel an
event. Where a notice states a deadline but not which gate it closes, the wording is quoted verbatim and no
field is filled.</p>
<h2>Sources</h2>
<table class="fields"><thead><tr><th>Source</th><th>Expected grade</th><th>Health</th><th>Policy review</th></tr></thead>
<tbody>{rows}</tbody></table>
<p>Every source is approved by hand: robots.txt read and recorded, the entry path scoped, the publisher
identity noted. Adding one is a pull request, not a config toggle.</p>
<h2>Re-running it</h2>
<pre><code>opindex crawl                     # read the approved sources
opindex export --out docs         # rewrite this site and the feeds
python tools/check_site.py        # gate the folder before it is committed</code></pre>
<p class="hint">The dataset, RSS and calendar are projections of the same validated rows, published by
rename so a failed build leaves the last good snapshot in place. What was checked before this release,
and what was not, is recorded in
<a href="{esc(BRAND.repo_url)}/blob/main/ACCEPTANCE.md">the acceptance log</a>.</p>
</section>"""
    return body


__all__ = [
    "MAX_CARDS",
    "Page",
    "build",
    "build_dataset",
    "build_status",
    "detail_page",
    "esc",
]
