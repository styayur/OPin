"""One crawl run, end to end: fetch, adapt, record, verify, store.

The pipeline is deliberately boring. Each source is fetched through the same
guarded client, each record is written inside its own transaction, and a record is
only published when the gate says so. When something goes wrong the last good
records stay exactly where they were.
"""

from __future__ import annotations

import hashlib
import re
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from crawler.adapters import UnknownAdapter, get_adapter
from crawler.adapters.base import Entry
from crawler.brand import user_agent as brand_user_agent
from crawler.config import EVIDENCE_DIR, FIXTURES_DIR
from crawler.extraction.dates import source_day
from crawler.models.opportunity import Opportunity
from crawler.models.source import SourceSpec
from crawler.record import RecordError, build_record, stable_id
from crawler.security.client import RestrictedClient
from crawler.security.urls import normalize_url
from crawler.sources import source_path_prefixes
from crawler.storage.db import Database, canonical_json
from crawler.verification.dedup import find_existing_duplicate, merge_alternate
from crawler.verification.grading import decide, grade_for
from crawler.verification.risks import detect_risks

MAX_BODY_BYTES = 4_000_000
_COUNTED = (
    "discovered",
    "inserted",
    "updated",
    "unchanged",
    "rejected",
    "quarantined",
    "merged",
    "requests",
)


@dataclass(slots=True)
class SourceOutcome:
    source_id: str
    discovered: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0
    quarantined: int = 0
    merged: int = 0
    requests: int = 0
    bytes_read: int = 0
    egress_mode: str = ""
    error: str | None = None
    notes: list[str] = field(default_factory=list)
    failed_details: dict[str, str] = field(default_factory=dict)
    parser_failures: dict[str, str] = field(default_factory=dict)
    rolled_back: bool = False
    redirects: list[dict] = field(default_factory=list)
    responses: list[dict] = field(default_factory=list)
    retry_until: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "discovered": self.discovered,
            "inserted": self.inserted,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "rejected": self.rejected,
            "quarantined": self.quarantined,
            "merged": self.merged,
            "requests": self.requests,
            "bytes_read": self.bytes_read,
            "egress_mode": self.egress_mode,
            "error": self.error,
            "notes": self.notes[:20],
            "rolled_back": self.rolled_back,
        }


@dataclass(slots=True)
class RunReport:
    run_id: int
    mode: str
    started_at: str
    finished_at: str = ""
    egress_mode: str = "none"
    outcomes: list[SourceOutcome] = field(default_factory=list)

    @property
    def totals(self) -> dict[str, int]:
        return {k: sum(getattr(o, k) for o in self.outcomes) for k in _COUNTED}

    @property
    def bytes_read(self) -> int:
        return sum(o.bytes_read for o in self.outcomes)

    @property
    def failed(self) -> bool:
        """Failed means nothing usable was written *and* at least one source broke."""
        return bool(self.outcomes) and not any(
            o.inserted + o.updated + o.unchanged + o.merged for o in self.outcomes
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "egress_mode": self.egress_mode,
            "totals": self.totals,
            "bytes_read": self.bytes_read,
            "sources": [o.as_dict() for o in self.outcomes],
        }


def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _slug(url: str) -> str:
    return _hash(url)[:20]


def save_page(source_id: str, url: str, text: str) -> str:
    """Keep the page that produced a record so the claim can be re-checked offline."""
    path = EVIDENCE_DIR / source_id / f"{_slug(url)}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def load_page(local_path: str | None) -> str | None:
    if not local_path:
        return None
    path = Path(local_path)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def read_document(
    client: RestrictedClient | None,
    db: Database,
    url: str,
    source_id: str,
    *,
    offline_text: str | None = None,
    accepted_url: list[str] | None = None,
    bind_identity: bool = False,
) -> tuple[str | None, str]:
    """Return ``(text, state)``: fresh, unchanged, fixture, or a fetch_error reason."""
    prior = db.document_state(url)
    if offline_text is not None:
        return offline_text, "fixture"
    if client is None:
        return None, "no_client"

    result = client.get(
        url,
        etag=(prior or {}).get("etag"),
        last_modified=(prior or {}).get("last_modified"),
    )
    if result.status in {500, 502, 503, 504} and client.requests_left:
        result = client.get(
            url, etag=(prior or {}).get("etag"), last_modified=(prior or {}).get("last_modified")
        )
    if result.not_modified:
        # A 304 only confirms a request that actually sent a validator. A
        # changed listing card deliberately clears both before fetching.
        # The client clears both conditional headers on every redirect.
        if result.hops or not prior or not (prior.get("etag") or prior.get("last_modified")):
            return None, "unexpected_304"
        db.record_document(**{**prior, "fetched_at": _now().isoformat(), "error": None})
        return load_page(prior.get("local_path")), "unchanged"
    if not result.ok:
        reason = (result.error.value if result.error else "unsuccessful") + f":{result.status}"
        _remember_failed_document(db, url, source_id, prior, result, reason)
        return None, f"fetch_error:{reason}"
    # Two approved URLs may be different applications. Reject the mismatch
    # before the response body can replace the requested notice in the cache.
    if bind_identity and normalize_url(result.url, strip_tracking=False) != normalize_url(
        url, strip_tracking=False
    ):
        reason = f"identity_mismatch:{result.status}"
        _remember_failed_document(db, url, source_id, prior, result, reason)
        return None, f"fetch_error:{reason}"
    if len(result.body or b"") > MAX_BODY_BYTES:
        return None, "too_large"

    if accepted_url is not None:
        accepted_url.append(result.url)
    text = result.text()
    digest = result.content_hash or _hash(text)
    unchanged = prior and prior.get("content_hash") == digest
    db.record_document(
        url=url,
        source_id=source_id,
        status=result.status,
        content_hash=digest,
        # Validators for the redirect target do not describe the request URL.
        etag=result.headers.get("etag") if result.url == url else None,
        last_modified=result.headers.get("last-modified") if result.url == url else None,
        fetched_at=_now().isoformat(),
        media_type=result.media_type,
        byte_size=len(result.body or b""),
        error=None,
        local_path=save_page(source_id, url, text),
    )
    return text, "unchanged" if unchanged else "fresh"


def _remember_failed_document(db, url, source_id, prior, result, reason: str) -> None:
    db.record_document(
        url=url,
        source_id=source_id,
        status=result.status or None,
        content_hash=(prior or {}).get("content_hash"),
        etag=(prior or {}).get("etag"),
        last_modified=(prior or {}).get("last_modified"),
        fetched_at=_now().isoformat(),
        media_type=result.media_type or None,
        byte_size=None,
        error=reason,
        local_path=(prior or {}).get("local_path"),
    )


def verify(
    opp: Opportunity, *, spec_grade: str, today: date, detail_fetched: bool
) -> tuple[Opportunity, str, bool, list[str]]:
    """Attach warnings, grade the record, run the publication gate."""
    warnings = detect_risks(opp, today=today, detail_fetched=detail_fetched)
    payload = opp.model_dump(mode="python")
    payload["source"]["last_verified_at"] = opp.verification.reviewed_at
    payload["verification"]["warnings"] = [w.model_dump(mode="python") for w in warnings]
    stamped = Opportunity.model_validate(payload)
    grade = grade_for(spec_grade, stamped, warnings)
    decision = decide(stamped, grade, warnings, today=today)
    final = stamped.model_dump(mode="python")
    final["verification"]["source_grade"] = grade
    final["verification"]["review_note"] = decision.as_note()[:580]
    return Opportunity.model_validate(final), grade, decision.publishable, decision.reasons


def _snapshot(client: RestrictedClient | None) -> tuple[int, int]:
    if client is None:
        return 0, 0
    return client.stats.requests, client.stats.bytes_read


def fixture_text(base: Path | None, url: str) -> str | None:
    if base is None:
        return None
    for candidate in (base / f"{_slug(url)}.html", base / f"{_slug(url)}.md"):
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return None


def collect_source(
    spec: SourceSpec,
    db: Database,
    *,
    client: RestrictedClient | None = None,
    today: date | None = None,
    limit: int | None = None,
    offline: bool = False,
) -> SourceOutcome:
    """Walk one source: the listing pages, then the detail page behind each row."""
    today = today or source_day(_now(), spec.timezone)
    outcome = SourceOutcome(source_id=spec.id)
    try:
        adapter = get_adapter(spec.adapter)
    except UnknownAdapter as exc:
        outcome.error = str(exc)
        return outcome

    base = Path(FIXTURES_DIR) / spec.id if offline else None
    listing_client = None if offline else client

    start_stats = _snapshot(client)

    def finish(done: SourceOutcome) -> SourceOutcome:
        done.requests = client.stats.requests - start_stats[0] if client else 0
        done.bytes_read = client.stats.bytes_read - start_stats[1] if client else 0
        return done

    for listing_url in spec.entry_urls:
        accepted_url = []
        text, state = read_document(
            listing_client,
            db,
            listing_url,
            spec.id,
            offline_text=fixture_text(base, listing_url),
            accepted_url=accepted_url,
            bind_identity=spec.adapter == "programme" or spec.id == "cie",
        )
        if text is None:
            outcome.notes.append(f"{state} for listing {listing_url}")
            outcome.error = outcome.error or state
            continue
        page_url = listing_url
        if spec.id == "datafountain" and accepted_url:
            # Reaching another allowed detail path does not make it a listing.
            if accepted_url[0] not in (listing_url, listing_url + "/"):
                outcome.error = "unexpected_listing_page"
                continue
            page_url = accepted_url[0]
        try:
            entries = list(adapter.entries(spec, text, page_url))
        except ValueError as exc:
            # Retain the failing ID without logging arbitrary third-party text.
            if spec.adapter != "programme":
                raise
            uid = stable_id(spec.id, listing_url)
            reason = str(exc)
            outcome.parser_failures[uid] = (
                reason
                if re.fullmatch(r"(?:Check|Missing) CERN [a-z ]{1,45}", reason)
                else "programme_layout"
            )
            outcome.error = "programme_parse_failure"
            # Keep the failure fatal to this batch. The remaining reviewed pages
            # are independent and still need their own evidence within budget.
            continue
        if entries and client and spec.id == "cie" and not offline:
            entries = pending_notices(db, entries)
        for entry in entries:
            if spec.adapter != "programme" and client is not None and client.requests_left <= 0:
                outcome.notes.append("request budget for this run is spent")
                return finish(outcome)
            if limit and outcome.discovered >= limit:
                outcome.notes.append(f"stopped at limit {limit}")
                return finish(outcome)
            outcome.discovered += 1
            entry.listing_url = entry.listing_url or listing_url
            _collect_entry(spec, adapter, db, entry, listing_url, today, outcome, client, base)
    return finish(outcome)


def pending_notices(db, entries):
    """Reserve detail slots for dated, unverified notices beyond the first listing page."""
    pending = []
    listed = {entry.url: entry for entry in entries}
    for row in db.iter_opportunities(publishable_only=True):
        url = row.source.canonical_url
        if (
            row.source.source_id == "cie"
            and (
                row.status == "unknown"
                or (
                    row.status == "archived"
                    and row.source.health == "unavailable"
                    and "status" not in row.verification.field_evidence
                )
            )
            and not row.verification.reviewed_at
            and (row.registration_deadline or row.submission_deadline)
            and re.fullmatch(r"https://www\.cie\.org\.cn/list_43/[0-9]+\.html", url)
            and stable_id("cie", url) == row.id
        ):
            # Do not pass old title or date hints as live evidence.
            pending.append(listed.pop(url, Entry(url, "")))
    return pending + list(listed.values())


def _readable_page(db: Database, url: str, today: date) -> str | None:
    """A detail page this source already stored today, read back without the network.

    Rebuilding from the copy on disk keeps records in step with the extraction
    code and spends no request, which is what lets a 15-request budget reach
    further down a listing on the next run instead of re-reading the same rows.
    """
    state = db.document_state(url)
    if not state or state.get("error") or not state.get("local_path"):
        return None
    if str(state.get("fetched_at") or "")[:10] != today.isoformat():
        return None
    return load_page(state["local_path"])


def _collect_entry(spec, adapter, db, entry, listing_url, today, outcome, client, base) -> None:
    """Fetch the detail page, build the record and let the gate decide its fate."""
    from crawler.adapters.programmes import programme_detail

    single = spec.adapter == "programme"
    cached = None if client is None or single else _readable_page(db, entry.url, today)
    if single:
        text = entry.fields["quote"]
    elif cached is not None:
        text = cached
    else:
        # A restored validator belongs to one reviewed detail and the same card.
        signature = _hash(repr(entry))
        marker = db.get_meta("card:" + entry.url)
        if marker and marker != signature:
            prior = db.document_state(entry.url)
            if prior:
                db.record_document(**{**prior, "etag": None, "last_modified": None})
        text, state = read_document(
            client,
            db,
            entry.url,
            spec.id,
            offline_text=fixture_text(base, entry.url),
            bind_identity=spec.id == "cie",
        )
        if client and text:
            db.set_meta("card:" + entry.url, signature)
        if text is None and state == "unchanged" and marker == signature:
            prior = db.get_opportunity(stable_id(spec.id, entry.url))
            if prior and prior.verification.reviewed_at and db.is_publishable(prior.id):
                stamp = _now()
                prior.source.last_seen_at = stamp
                prior.source.last_verified_at = stamp
                prior.verification.reviewed_at = stamp
                db.upsert_opportunity(prior, publishable=True, source_id=spec.id)
                outcome.unchanged += 1
                return
        if text is None:
            outcome.notes.append(f"{state} for {entry.url}")
            if client and state == "unexpected_304":
                outcome.error = state
                outcome.rejected += 1
                return
            if client and state.startswith("fetch_error:"):
                outcome.error = state
                outcome.failed_details[stable_id(spec.id, entry.url)] = state
                if state.startswith("fetch_error:identity_mismatch:"):
                    outcome.rejected += 1
                    return
    if not text and db.get_opportunity(stable_id(spec.id, entry.url)) is not None:
        outcome.rejected += 1
        return
    parsed = (
        programme_detail(entry)
        if single
        else adapter.detail(spec, text, entry.url)
        if text
        else None
    )
    if parsed is not None and not parsed.body.strip():
        # The page was reachable but yielded nothing to read from: treat the row as
        # listing-only rather than inventing fields from an unusable document.
        parsed = None
    try:
        offline = base is not None
        # A programme's listing is its evidence, even for multiple entries on a
        # single timetable. Parsing can finish in a later second than the fetch.
        stamp = (
            datetime.fromisoformat(db.document_state(listing_url)["fetched_at"])
            if single and client and not offline
            else _now()
        )
        record = build_record(
            spec,
            entry,
            parsed,
            fetched_at=stamp,
            health="unknown" if offline else "fresh",
            today=today,
        )
        if spec.id == "cern" and client and not record.source.content_hash:
            raise RecordError("Missing CERN eligibility section")
        if client and parsed and not record.source.content_hash:
            record.source.content_hash = (db.document_state(entry.url) or {}).get("content_hash")
        if spec.id == "datafountain" and client and not offline:
            # The listing was read before the detail. Keep that observation
            # time on the card fields, including after a validated redirect.
            observed = datetime.fromisoformat(db.document_state(listing_url)["fetched_at"])
            for proof in record.verification.field_evidence.values():
                if proof.source_url == entry.listing_url:
                    proof.observed_at = observed
        prior = db.get_opportunity(record.id)
        if prior and prior.verification.reviewed_at and not parsed:
            outcome.rejected += 1
            return
        if offline:
            if record.status in ("open", "rolling", "upcoming"):
                record.status = "unknown"
            record.source.last_seen_at = None
            record.source.first_seen_at = None
            record.verification.reviewed_at = None
            if prior and prior.verification.reviewed_at:
                outcome.unchanged += 1
                return
        if prior and record.status in {"cancelled", "archived"}:
            for key in ("registration_deadline", "submission_deadline"):
                if (
                    not getattr(record, key)
                    and getattr(prior, key)
                    and key in prior.verification.field_evidence
                ):
                    setattr(record, key, getattr(prior, key))
                    record.date_precision[key] = prior.date_precision[key]
                    record.verification.field_evidence[key] = prior.verification.field_evidence[
                        key
                    ].model_copy(update={"method": "carry_forward"})
        if prior:
            record.alternates = prior.alternates
            record.created_at = prior.created_at
            record.source.first_seen_at = prior.source.first_seen_at or record.source.first_seen_at
        if not parsed:
            record.verification.reviewed_at = None
        if cached and parsed and not offline:
            observed = datetime.fromisoformat(db.document_state(entry.url)["fetched_at"])
            record.verification.reviewed_at = observed
            for proof in record.verification.field_evidence.values():
                if proof.source_url == entry.url:
                    proof.observed_at = observed

    except (RecordError, ValueError) as exc:
        outcome.rejected += 1
        outcome.notes.append(f"rejected {entry.url}: {exc}")
        return
    final, _grade, publishable, reasons = verify(
        record,
        spec_grade=spec.expected_grade,
        today=today,
        detail_fetched=parsed is not None,
    )
    try:
        with db.transaction():
            _write(db, final, spec.id, publishable, reasons, outcome)
    except Exception as exc:  # one bad row must not abort the source
        outcome.rejected += 1
        outcome.notes.append(f"write failed for {entry.url}: {type(exc).__name__}: {exc}")


def _write(
    db: Database, opp: Opportunity, source_id: str, publishable: bool, reasons, outcome
) -> None:
    duplicate = find_existing_duplicate(db, opp)
    if duplicate is not None:
        if publishable != db.is_publishable(duplicate.id):
            outcome.rejected += 1
            return
        merged = merge_alternate(duplicate, opp)
        db.upsert_opportunity(
            merged,
            publishable=publishable,
            source_id=merged.source.source_id,
            content_hash=_hash(canonical_json(merged)),
        )
        db.link_source(merged)
        db.store_evidence(merged)
        outcome.merged += 1
        return
    if publishable:
        db.release_quarantine(opp.id)
    state = db.upsert_opportunity(
        opp, publishable=publishable, source_id=source_id, content_hash=_hash(canonical_json(opp))
    )
    db.link_source(opp)
    db.store_evidence(opp)
    if state == "new":
        outcome.inserted += 1
    elif state == "updated":
        outcome.updated += 1
    else:
        outcome.unchanged += 1
    if not publishable:
        outcome.quarantined += 1
        db.quarantine(
            opp.id, reasons[0] if reasons else "gate_rejected", "; ".join(reasons), source_id
        )


class _RollbackSource(Exception):
    """Retain the diagnostics outside the failed database transaction."""


def run_isolated(specs, db):
    return run(specs, db, isolate=True)


def run(
    specs: list[SourceSpec],
    db: Database,
    *,
    client: RestrictedClient | None = None,
    mode: str = "live",
    isolate: bool = False,
    today: date | None = None,
    limit: int | None = None,
) -> RunReport:
    """Crawl every source in turn; one broken source never stops the others."""
    started = _now()
    if db.count() == 0:
        db.set_meta("extraction_version", "discovery")
    report = RunReport(
        run_id=db.start_run(mode, [s.id for s in specs]),
        mode=mode,
        started_at=started.isoformat(),
        egress_mode="offline" if mode == "offline" else "unknown",
    )
    offline = mode == "offline"
    for spec in specs:
        # Each source gets its own client, so its own request budget is the limit.
        own = None if offline or client is not None else client_for(spec)
        active = None if offline else client if own is None else own
        try:
            with db.transaction() if isolate else nullcontext():
                outcome = collect_source(
                    spec, db, client=active, today=today, limit=limit, offline=offline
                )
                if isolate and (
                    outcome.error
                    or outcome.rejected
                    or not outcome.discovered
                    or outcome.failed_details
                    or outcome.parser_failures
                ):
                    raise _RollbackSource
        except _RollbackSource:
            outcome.rolled_back = True
            outcome.error = outcome.error or "incomplete_source"
            outcome.inserted = outcome.updated = outcome.merged = outcome.quarantined = 0
            outcome.unchanged = 0
        except (ValueError, UnicodeError) as exc:
            outcome = SourceOutcome(spec.id, error=type(exc).__name__, rolled_back=isolate)
            if own is not None:
                outcome.requests = own.stats.requests
                outcome.bytes_read = own.stats.bytes_read
        finally:
            if own is not None:
                own.close()
        if own is not None:
            outcome.egress_mode = own.egress_mode()
            outcome.redirects = own.stats.redirects
            outcome.responses = own.stats.responses
            outcome.retry_until = own.stats.retry_until
        if not offline:
            _mark_source(db, spec, outcome)
        elif not db.source_row(spec.id):
            db.upsert_source(spec.as_row(health="unknown"))

        report.outcomes.append(outcome)
    seen = {o.egress_mode for o in report.outcomes if o.egress_mode}
    if seen:
        report.egress_mode = ",".join(sorted(seen))
    totals = report.totals
    db.finish_run(
        report.run_id,
        discovered=totals["discovered"],
        inserted=totals["inserted"],
        updated=totals["updated"],
        unchanged=totals["unchanged"],
        rejected=totals["rejected"],
        requests=totals["requests"],
        bytes_read=report.bytes_read,
        egress_mode=report.egress_mode,
        status="failed"
        if report.failed
        else ("partial" if any(o.error or o.rejected for o in report.outcomes) else "ok"),
        notes="; ".join(f"{o.source_id}: {o.error}" for o in report.outcomes if o.error)[:500],
    )
    if offline:
        db.set_meta("last_replay_at", _now().isoformat())
    elif totals["discovered"] and not report.failed:
        db.set_meta("last_live_at", _now().isoformat())
    db.set_meta("last_run_at", _now().isoformat())
    report.finished_at = _now().isoformat()
    return report


def _mark_source(db: Database, spec: SourceSpec, outcome: SourceOutcome) -> None:
    prior = db.source_row(spec.id)
    failures = int(prior["consecutive_failures"]) if prior else 0
    broke = bool(outcome.error or outcome.rejected) or not outcome.discovered
    row = spec.as_row(health="stale" if broke else "fresh", last_error=outcome.error)
    row["consecutive_failures"] = failures + 1 if broke else 0
    row["last_run_at"] = _now().isoformat()
    db.upsert_source(row)


def client_for(spec: SourceSpec) -> RestrictedClient:
    """A client that can only reach one source, for as many requests as that source allows."""
    from crawler.config import build_policy, load_egress

    policy = build_policy(
        set(spec.allowed_hosts),
        allowed_paths=source_path_prefixes(spec),
        egress=load_egress(),
    )
    client = RestrictedClient(
        policy,
        max_requests=spec.max_requests_per_run,
        requests_per_second=spec.requests_per_second,
        max_bytes=spec.max_bytes_per_response,
        user_agent=brand_user_agent(),
    )
    client.enforce_robots = True
    return client


__all__ = [
    "MAX_BODY_BYTES",
    "RunReport",
    "SourceOutcome",
    "client_for",
    "collect_source",
    "fixture_text",
    "load_page",
    "read_document",
    "run",
    "save_page",
    "verify",
]
