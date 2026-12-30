"""Build an isolated candidate in a disposable CI checkout. Never push or deploy."""

import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from crawler.models.opportunity import DATE_FIELDS, Opportunity
from crawler.pipeline import pending_notices
from crawler.pipeline import run_isolated as run
from crawler.publish import portal_record
from crawler.receipts import fingerprint, provenance
from crawler.record import stable_id
from crawler.security.urls import normalize_url
from crawler.site import build
from crawler.sources import load_registry
from crawler.storage.db import Database


def restore(db, site, specs):
    payload = json.loads((site / "data/opportunities.json").read_text(encoding="utf-8"))
    status = json.loads((site / "data/status.json").read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or "quality" not in payload:
        raise ValueError("Re-extract legacy data before refreshing")
    db.set_meta("extraction_version", "discovery")
    prior = {s["id"]: s for s in status["sources"]}
    for spec in specs:
        row = spec.as_row()
        row.update(prior.get(spec.id, {}))
        db.upsert_source(row)
    for item in payload["items"]:
        for field, value in payload["coarse_dates"].get(item["id"], {}).items():
            if field not in DATE_FIELDS:
                raise ValueError("Unknown date field")
            item[field] = value + ("-01-01" if len(value) == 4 else "-01")
        record = Opportunity.model_validate(item)
        # The reviewed site's changes.json already contains its discovery history.
        db.upsert_opportunity(
            record, publishable=True, source_id=record.source.source_id, log_discovery=False
        )
    return prior


def due_sources(specs, prior, state, now, records=()):
    from crawler.continuity import Cadence

    due = []
    for spec in specs:
        retry = state.get("retry_until", {}).get(spec.id)
        if retry and now < datetime.fromisoformat(retry):
            continue
        policy = Cadence(**state.get("cadence", {}).get(spec.id, {}))
        source_rows = [o for o in records if o.source.source_id == spec.id]
        wait = policy.interval(spec, source_rows, now)
        stamps = [prior.get(spec.id, {}).get("last_run_at"), state.get("attempts", {}).get(spec.id)]
        if all(not stamp or now - datetime.fromisoformat(stamp) >= wait for stamp in stamps):
            due.append(spec)
    return due


def validators(db):
    # Never export pages, cookies, URLs with query parameters, or arbitrary headers.
    result = []
    for o in db.iter_opportunities(publishable_only=True):
        for url in (o.source.canonical_url, o.source.canonical_url + "/"):
            card = db.get_meta("card:" + url)
            row = db.document_state(url)
            if not card or not row or row["error"] or not o.verification.reviewed_at or "?" in url:
                continue
            if not (row["etag"] or row["last_modified"]):
                continue
            result.append(
                dict(
                    url=url,
                    card=card,
                    updated=o.updated_at.isoformat(),
                    etag=row["etag"],
                    last_modified=row["last_modified"],
                )
            )
    return result


def hydrate(db, rows):
    for row in rows:
        url = row["url"]
        for key in ("etag", "last_modified"):
            if row[key] and (
                not row[key].isascii() or not row[key].isprintable() or len(row[key]) > 256
            ):
                raise ValueError("Invalid validator")
        for o in db.iter_opportunities(publishable_only=True):
            if (
                url.rstrip("/") != o.source.canonical_url
                or row["updated"] != o.updated_at.isoformat()
            ):
                continue
            db.set_meta("card:" + url, row["card"])
            db.record_document(
                url=url,
                source_id=o.source.source_id,
                status=200,
                etag=row["etag"],
                last_modified=row["last_modified"],
                fetched_at=o.updated_at.isoformat(),
            )
            break


def diagnostics(report):
    receipts = []
    for outcome in report.outcomes:
        # Keep safe diagnostics in the Actions log even when no bundle can be built.
        receipt = outcome.as_dict()
        receipt.pop("notes")
        receipt["error"] = bool(outcome.error)
        if outcome.error and re.fullmatch(
            r"fetch_error:[a-z_]+:(?:None|[0-9]{1,3})", outcome.error
        ):
            receipt["fetch_error"] = outcome.error
        receipt["failed_details"] = {
            uid: error
            for uid, error in outcome.failed_details.items()
            if re.fullmatch(r"[a-z0-9_-]+-[0-9a-f]{16}", uid)
            and re.fullmatch(r"fetch_error:[a-z_]+:(?:None|[0-9]{1,3})", error)
        }
        receipt["parser_failures"] = {
            uid: reason
            for uid, reason in outcome.parser_failures.items()
            if re.fullmatch(r"[a-z0-9_-]+-[0-9a-f]{16}", uid)
            and re.fullmatch(r"programme_layout|(?:Check|Missing) CERN [a-z ]{1,45}", reason)
        }
        receipt["redirects"] = outcome.redirects
        if outcome.retry_until:
            receipt["retry_until"] = outcome.retry_until
        receipts.append(receipt)
    return receipts


def _interval(report):
    try:
        start = datetime.fromisoformat(report.started_at)
        finish = datetime.fromisoformat(report.finished_at)
    except (ValueError, TypeError):
        return None
    if start.utcoffset() is None or finish.utcoffset() is None or finish < start:
        return None
    return start, finish


def observed_in_run(record, previous, report, spec):
    """A changed timestamp alone cannot demonstrate that the detail was reached."""
    if not record or report.mode != "live" or not (interval := _interval(report)):
        return False
    source = record.source
    stamp = record.verification.reviewed_at
    proof = record.verification.field_evidence.get("title")
    return bool(
        stamp
        and stamp.utcoffset() is not None
        and source.source_id == spec.id
        and source.health == "fresh"
        and source.last_seen_at == source.last_verified_at == stamp
        and (not previous or (previous.utcoffset() is not None and stamp > previous))
        and interval[0] <= stamp <= interval[1]
        and stable_id(spec.id, source.canonical_url) == record.id
        and proof
        and proof.state == "observed"
        and not proof.conflict
        and proof.method != "carry_forward"
        and proof.observed_at == stamp
        and proof.excerpt == record.title
        and (
            proof.source_url in spec.entry_urls
            if spec.id == "esa"
            else normalize_url(proof.source_url) == source.canonical_url
        )
    )


def guard(
    report,
    before,
    after,
    *,
    pending=(),
    missing_details=(),
    expected_sources=None,
    expected_details=(),
):
    for receipt in diagnostics(report):
        print(json.dumps(receipt, sort_keys=True))
    actual = [o.source_id for o in report.outcomes]
    if expected_sources is not None and sorted(actual) != sorted(expected_sources):
        raise ValueError("Source receipts do not match the due sources")
    if not actual or any(o.egress_mode != "direct" or o.requests <= 0 for o in report.outcomes):
        raise ValueError("Missing direct collection evidence")
    if report.failed or any(
        o.error or o.rejected or o.failed_details or o.parser_failures or not o.discovered
        for o in report.outcomes
    ):
        raise ValueError("Collection failed or listing unexpectedly empty")
    if before - after:
        raise ValueError("Lost records without withdrawal evidence")
    if pending:
        raise ValueError(f"Active programmes missing from refresh: {sorted(pending)}")
    if missing_details:
        raise ValueError(f"Unverified notices missing from refresh: {sorted(missing_details)}")
    if report.mode != "live" or report.egress_mode != "direct":
        raise ValueError("Missing direct batch evidence")
    if not _interval(report):
        raise ValueError("Invalid live collection interval")
    # Count physical pages, not programme IDs. ESA advertises several
    # applications on one timetable, while CERN uses one page per entry.
    sources = {s.id: s for s in load_registry().enabled_sources()}
    for outcome in report.outcomes:
        spec = sources.get(outcome.source_id)
        if not spec:
            raise ValueError("Source receipts include an unregistered source")
        minimum = len(spec.entry_urls) if spec.adapter == "programme" else 1
        if spec.id == "cie":
            minimum += len(expected_details)
        if not minimum <= outcome.requests <= spec.max_requests_per_run:
            raise ValueError(f"Invalid request coverage for {spec.id}")


def successful_partition(report, expected, before, after):
    """Only omit a failed source if the transaction provably left every record intact."""
    from dataclasses import replace

    if sorted(o.source_id for o in report.outcomes) != sorted(expected):
        raise ValueError("Source receipts do not match the due sources")
    failed = set()
    for o in report.outcomes:
        if not o.rolled_back:
            continue
        failed.add(o.source_id)
        prior = {k: v for k, v in before.items() if v.source.source_id == o.source_id}
        current = {k: v for k, v in after.items() if v.source.source_id == o.source_id}
        if (
            not o.error
            or o.inserted
            or o.updated
            or o.merged
            or prior != current
            or o.requests > expected[o.source_id].max_requests_per_run
        ):
            raise ValueError("Rollback verification failed")
    if not failed:
        return report, failed
    remaining = [o for o in report.outcomes if o.source_id not in failed]
    if not remaining:
        raise ValueError("No source succeeded")
    return replace(
        report, outcomes=remaining, egress_mode=",".join(sorted({o.egress_mode for o in remaining}))
    ), failed


def recovery_records(report, before, after, policies, pending):
    """Save review material only. Never restore these rows into the trusted public tree."""
    from crawler.publish import public_dict

    excluded = {uid.rsplit("-", 1)[0] for uid in pending}
    accepted = {
        o.source_id
        for o in report.outcomes
        if o.source_id not in excluded
        and not o.rolled_back
        and not o.error
        and not o.rejected
        and not o.parser_failures
        and not o.failed_details
        and o.discovered
        and o.requests > 0
        and o.egress_mode == "direct"
    }
    if before.keys() - after.keys():
        raise ValueError("Lost records without withdrawal evidence")
    return [
        public_dict(o)
        for uid, o in sorted(after.items())
        if uid in before
        and o.source.source_id in accepted
        and observed_in_run(o, before[uid], report, policies[o.source.source_id])
    ]


def hold_discoveries(db, baseline, report):
    """Keep newly discovered IDs out of the closed, reviewed Horizon cohort.

    The independent gate still sees every previously checked record and its changes.
    A missing review for one of those records must fail the build.
    """
    outcomes = {o.source_id: o for o in report.outcomes if not o.rolled_back}
    queue = {}
    for item in list(db.iter_opportunities(publishable_only=True)):
        if item.id in baseline:
            continue
        sid = item.source.source_id
        if sid not in outcomes or stable_id(sid, item.source.canonical_url) != item.id:
            raise ValueError("Unattributed discovery")
        db.quarantine(item.id, "pending_field_review", source_id=sid)
        outcomes[sid].quarantined += 1
        queue[item.id] = dict(
            source=sid, digest=item.source.content_hash, reason="pending_field_review"
        )
        print(f"::warning::Held {item.id} pending independent field review")
    return queue


def collection_audit(report, policies, after, queue):
    sources = {}
    for o in report.outcomes:
        sid = o.source_id
        sources[sid] = dict(
            policy=policies[sid].policy_review.redistribution_terms,
            responses=o.responses,
            rolled_back=o.rolled_back,
            observations={
                uid: dict(
                    precision=item.date_precision,
                    evidence=fingerprint(
                        portal_record(item).verification.model_dump(mode="json")["field_evidence"]
                    ),
                    observed=item.verification.reviewed_at.isoformat(),
                )
                for uid, item in after.items()
                if not o.rolled_back and observed_in_run(item, None, report, policies[sid])
            },
        )
    return dict(
        **provenance(), run=os.getenv("GITHUB_RUN_ID", "local"), queue=queue, sources=sources
    )


def refresh(site, output, checkpoint, *, now=None):
    from crawler.config import load_egress
    from crawler.continuity import health, update_cadence
    from crawler.publish import write_atomic
    from tools.bundle import package

    specs = load_registry().enabled_sources()
    now = now or datetime.now(UTC)
    state = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
    with TemporaryDirectory() as folder:
        db = Database(Path(folder) / "candidate.sqlite3")
        try:
            prior = restore(db, site, specs)
            if fallback := os.environ.get("OPIN_HOLD_FROM"):
                # A lost artifact could conceal any attempt up to that run's completion.
                attempts = state.setdefault("attempts", {})
                for spec in specs:
                    if spec.id not in attempts or datetime.fromisoformat(
                        attempts[spec.id]
                    ) < datetime.fromisoformat(fallback):
                        attempts[spec.id] = fallback
            due = due_sources(
                specs, prior, state, now, list(db.iter_opportunities(publishable_only=True))
            )
            print("Due", [s.id for s in due])
            if due and load_egress()["tunnel_ranges"]:
                raise ValueError("Strict direct egress required")
            policies = {s.id: s for s in due}
            programmes = {s.id for s in due if s.adapter == "programme"}
            active = {"open", "rolling", "upcoming"}
            expected_active = {
                o.id
                for o in db.iter_opportunities(publishable_only=True)
                if o.source.source_id in programmes and o.status in active
            }
            # An otherwise successful listing does not verify a previously
            # unavailable notice. Require a fresh, attributed detail observation.
            expected_details = (
                {stable_id("cie", entry.url) for entry in pending_notices(db, [])}
                if any(spec.id == "cie" for spec in due)
                else set()
            )
            baseline = {o.id: o for o in db.iter_opportunities(publishable_only=True)}
            before = {uid: o.verification.reviewed_at for uid, o in baseline.items()}
            held = json.loads(Path("sources/held.json").read_text())
            for uid, reason in held.items():
                if uid not in before:
                    db.quarantine(uid, reason)
            hydrate(db, state.get("validators", []))
            attempts = state.setdefault("attempts", {})
            checkpoint.parent.mkdir(parents=True, exist_ok=True)

            def save():
                write_atomic(checkpoint, json.dumps(state, indent=2))

            if due:
                # A hard kill can bypass finally. Reserve through the job timeout
                # before any request, then replace with the actual completion.
                reserve = (now + timedelta(minutes=35)).isoformat()
                attempts.update({s.id: reserve for s in due})
                save()
                try:
                    report = run(due, db)
                finally:
                    attempts.update({s.id: datetime.now(UTC).isoformat() for s in due})
                    save()
                print(report.totals)
                for outcome in report.outcomes:
                    if outcome.retry_until:
                        state.setdefault("retry_until", {})[outcome.source_id] = outcome.retry_until
                update_cadence(state, report, due)
                save()
                queue = hold_discoveries(db, baseline, report)
                after = {o.id: o for o in db.iter_opportunities(publishable_only=True)}
                expected_active.update(
                    uid
                    for uid, o in after.items()
                    if o.source.source_id in programmes and o.status in active
                )
                observed = {
                    uid: after[uid].verification.reviewed_at.isoformat()
                    for uid in sorted(expected_active | expected_details)
                    if observed_in_run(
                        after.get(uid), before.get(uid), report, policies[uid.rsplit("-", 1)[0]]
                    )
                }
                pending = expected_active - observed.keys()
                missing_details = expected_details - observed.keys()
                write_atomic(
                    checkpoint.with_name("collection.json"),
                    json.dumps(
                        {
                            "audit": collection_audit(report, policies, after, queue),
                            "started": report.started_at,
                            "finished": report.finished_at,
                            "sources": diagnostics(report),
                            "expected_sources": sorted(s.id for s in due),
                            "expected_active": sorted(expected_active),
                            "observed": observed,
                            "missing_active": sorted(pending),
                            "expected_details": sorted(expected_details),
                            "missing_details": sorted(missing_details),
                            "lost": sorted(before.keys() - after.keys()),
                        },
                        sort_keys=True,
                    ),
                )
                if any(o.rolled_back for o in report.outcomes):
                    rows = recovery_records(
                        report, before, after, policies, pending | missing_details
                    )
                    if rows:
                        write_atomic(
                            checkpoint.with_name("recovery.json"),
                            json.dumps(dict(published=False, requires_review=True, items=rows)),
                        )
                accepted, failed = successful_partition(report, policies, baseline, after)
                guard(
                    accepted,
                    before.keys(),
                    after.keys(),
                    pending={uid for uid in pending if uid.rsplit("-", 1)[0] not in failed},
                    missing_details=missing_details if "cie" not in failed else set(),
                    expected_details=expected_details,
                    expected_sources=policies.keys() - failed,
                )
                for sid in sorted(failed):
                    print(f"::warning::Source {sid} isolated, observations not advanced")
                state["validators"] = validators(db)
            save()
            staged = Path(folder) / "docs"
            staged.mkdir()
            (staged / "data").mkdir()
            for name in ("opportunities.json", "changes.json"):
                (staged / "data" / name).write_bytes((site / "data" / name).read_bytes())
            print(build(db, staged))
            actual = json.loads((staged / "data/opportunities.json").read_bytes())
            if due:
                batch_path = checkpoint.with_name("collection.json")
                batch = json.loads(batch_path.read_bytes())
                batch["audit"]["candidate"] = fingerprint(actual)
                write_atomic(batch_path, json.dumps(batch, sort_keys=True))
            previous = json.loads((site / "data/opportunities.json").read_bytes())
            status = health(
                actual,
                previous,
                {r["opportunity_id"] for r in db.quarantined()},
                held,
                diagnostics(report) if due else [],
                specs,
            )
            write_atomic(checkpoint.with_name("health.json"), json.dumps(status, sort_keys=True))
            output.mkdir(parents=True, exist_ok=True)
            package(staged, output / "candidate.zip")
            (output / "opportunities.json").write_bytes(
                (staged / "data/opportunities.json").read_bytes()
            )
            (output / "held.json").write_text(
                json.dumps(
                    {r["opportunity_id"]: r["reason"] for r in db.quarantined()},
                    sort_keys=True,
                    indent=2,
                )
            )
        finally:
            db.close()


if __name__ == "__main__":
    refresh(Path("docs"), Path("dist/review"), Path("data/private/state/cadence.json"))
