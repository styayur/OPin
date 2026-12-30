"""Replayable source health. A retrieval and an opening declaration are different facts."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import timedelta

from crawler.config import SOURCES_DIR
from crawler.continuity import Cadence
from crawler.nexus import moment
from crawler.security.urls import parse_url
from crawler.sources import load_registry

LEGACY_RECEIPTS = "api/v1/legacy-observations.json"


def prior_attempts(now):
    """A checkpoint may delay the next request. It can never attest to page contents."""
    checkpoint = json.loads((SOURCES_DIR / "unpublished.json").read_bytes())
    return {
        key: {"attempted": stamp, "run": checkpoint["run"], "digest": checkpoint["digest"]}
        for key, stamp in checkpoint["attempts"].items()
        if moment(stamp) <= now
    }


def feed_delay(config, receipt):
    """Retry on later cycles, with bounded backoff. Never retry in a request loop."""
    minimum = timedelta(hours=config["interval_hours"])
    if receipt.get("retry_until"):
        floor = moment(receipt["retry_until"]) - moment(receipt["attempted"])
    else:
        floor = timedelta()
    if not receipt.get("error"):
        return max(minimum, floor)
    base = 2 if receipt["error"] == "empty" else 4
    exponent = min(3, max(0, receipt.get("failures", 1) - 1))
    return max(floor, minimum * min(16, base * 2**exponent))


def host_holds(config, prior, now):
    """An access stop applies to the whole API host, including on following runs."""
    holds = {}
    for key, receipt in prior.items():
        if key not in config["feeds"] or (
            not receipt.get("retry_until")
            and receipt.get("error")
            not in {
                "blocked_policy",
                "access_denied",
                "rate_limited",
            }
        ):
            continue
        until = moment(receipt["attempted"]) + feed_delay(config, receipt)
        host = parse_url(config["feeds"][key][0]).host
        if until > now and (host not in holds or until > holds[host][0]):
            holds[host] = (until, key)
    return holds


def legacy_attempts(prior, folder, run_id, digest, accepted):
    """Retain only safe counters from authenticated Actions artifacts, never validators."""
    report = json.loads((folder / "collection.json").read_bytes())
    checkpoint = json.loads((folder / "cadence.json").read_bytes())
    policies = {spec.id: spec for spec in load_registry().enabled_sources()}
    if (
        not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
        or sorted({r["source_id"] for r in report["sources"]}) != sorted(report["expected_sources"])
        or len(report["expected_sources"]) != len(report["sources"])
    ):
        raise ValueError("Invalid diagnostic receipt")
    result = prior.copy()
    for entry in report["sources"]:
        key = entry["source_id"]
        attempted = checkpoint["attempts"][key]
        if (
            key not in policies
            or not 0 <= entry["requests"] <= policies[key].max_requests_per_run
            or moment(attempted) < moment(report["finished"])
            or any(
                type(entry[k]) is not int or entry[k] < 0
                for k in ("requests", "rejected", "discovered", "quarantined")
            )
        ):
            raise ValueError("Invalid source diagnostics")
        if key in result and moment(result[key]["attempted"]) >= moment(attempted):
            continue
        reason = entry.get("fetch_error", "")
        if reason and not re.fullmatch(r"fetch_error:[a-z_]+:(?:None|[0-9]{1,3})", reason):
            raise ValueError("Invalid fetch diagnostic")
        if any(x["decision"] == "downgrade" for x in entry["redirects"]):
            reason = "https_downgrade"
        elif entry["parser_failures"]:
            reason = "parser_failure"
        elif not reason and (
            entry["error"] or entry["rolled_back"] or entry["failed_details"] or entry["rejected"]
        ):
            reason = "source_failure"
        elif not reason and any(
            uid.startswith(key + "-")
            for uid in report["missing_active"] + report["missing_details"]
        ):
            reason = "missing_detail"
        elif not reason and (not accepted or entry["egress_mode"] != "direct"):
            reason = "unpublished_batch"
        cadence = checkpoint.get("cadence", {}).get(key, {})
        Cadence(**cadence)
        result[key] = {
            "run": str(int(run_id)),
            "digest": digest,
            "attempted": attempted,
            "cadence": cadence,
            **({"retry_until": entry["retry_until"]} if entry.get("retry_until") else {}),
            "error": reason or None,
            **{k: entry[k] for k in ("requests", "discovered", "rejected", "quarantined")},
        }
    return result


def _action(state, reason, code):
    if reason == "https_downgrade":
        return "reject_downgrade"
    if state == "BLOCKED_POLICY":
        return "hold_until_policy_allows"
    if state == "RETIRED":
        return "preserve_history"
    if code == 404 or reason == "fetch_error:http_error:404":
        return "verify_official_replacement"
    if reason == "oversize":
        return "paginate_or_review_limit"
    if reason in {
        "empty",
        "XMLSyntaxError",
        "invalid_media_type",
        "parser_failure",
        "ValueError",
        "invalid_layout",
        "missing_detail",
    }:
        return "check_schema_and_evidence"
    if reason == "unpublished_batch":
        return "await_verified_batch"
    if state in {"DEGRADED", "STALE"}:
        return "retry_when_due"
    if state == "PARTIAL":
        return "retain_unseen_review_gaps"
    if state == "QUARANTINED":
        return "review_before_activation"
    return "monitor"


def _sample(rows):
    return {
        "valid": len(rows),
        "declared_open": sum(r.status == "open" for r in rows),
        "with_fields": sum(bool(r.rules or r.evidence.get("eligibility")) for r in rows),
    }


def _changes(old, new, history, repeated, complete, known):
    """Keep deltas on a replay. Do not invent changes for previously unseen snapshots."""
    sample = _sample(new)
    if repeated:
        return {
            name: history[name] for name in ("inserted", "updated", "deletion_candidates", "alerts")
        }
    before = {r.id: r for r in old if r.status != "unavailable"}
    after = {r.id: r for r in new}
    alerts = []
    if not complete:
        alerts.append("incomplete")
    if len(before) >= 5:
        if 2 * sample["valid"] < len(before):
            alerts.append("volume_drop")
        if sample["valid"]:
            prior = _sample(list(before.values()))
            for k, warning in (
                ("declared_open", "opening_shift"),
                ("with_fields", "coverage_drop"),
            ):
                shift = prior[k] / len(before) - sample[k] / sample["valid"]
                if (abs(shift) if k == "declared_open" else shift) > 0.25:
                    alerts.append(warning)
    ignore = {"observed", "expires", "updated", "layer", "evidence", "alternatives"}
    return {
        "inserted": len(after.keys() - before.keys()) if known else None,
        "updated": sum(
            before[key].model_dump(exclude=ignore) != after[key].model_dump(exclude=ignore)
            for key in before.keys() & after.keys()
        )
        if known
        else None,
        "deletion_candidates": len(before.keys() - after.keys()) if complete and known else 0,
        "alerts": alerts,
    }


def _time(values, func=max):
    return func((v for v in values if v), key=moment, default=None)


def _status(reason, *, paused, stale, empty, complete, rejected):
    if reason in {"blocked_policy", "access_denied", "https_downgrade"} or (
        reason and reason.startswith("fetch_error:blocked_policy:")
    ):
        return "BLOCKED_POLICY"
    if paused:
        return "RETIRED" if paused == "retired" else "QUARANTINED"
    if reason:
        return "DEGRADED"
    if stale:
        return "STALE"
    if empty:
        return "EMPTY_VALID"
    return "HEALTHY" if complete and not rejected else "PARTIAL"


def annotate(site, sources, rows, previous, receipts, config, now, legacy):
    """Health is stamped at the snapshot instant. Unknown counters stay null."""
    states = {s["id"]: s for s in json.loads((site / "data/status.json").read_bytes())["sources"]}
    attempts_path = site / LEGACY_RECEIPTS
    attempts = json.loads(attempts_path.read_bytes()) if attempts_path.exists() else {}
    specs = {s.id: s for s in load_registry().enabled_sources()}
    holds = host_holds(config, receipts, now)
    unpublished = prior_attempts(now)
    old = defaultdict(list)
    public = defaultdict(list)
    original = defaultdict(list)
    for row in previous.items if previous else ():
        old[row.source].append(row)
    for row in rows:
        public[row.source].append(row)
    for row in legacy.items:
        original[row.source.source_id].append(row)
    for key, info in sources.items():
        retained = public[key]
        prior = previous.sources.get(key, {}) if previous else {}
        history = prior.get("health", {})
        receipt = receipts.get(key, {})
        new = [r for r in retained if r.status != "unavailable"]
        stamps = [r.observed for r in new]
        rights = info.get("policy")
        code = receipt.get("status")
        scope = "feed"
        if key in specs:
            scope = "legacy"
            spec = specs[key]
            status = states[key]
            last_success = status["last_run_at"] if not status.get("last_error") else None
            receipt = attempts.get(key, {})
            attempted = _time([status["last_run_at"], receipt.get("attempted")])
            if receipt.get("attempted") != attempted:
                receipt = {}
            error = receipt.get("error") or status.get("last_error")
            complete = not error and bool(last_success and new)
            rights = spec.policy_review.redistribution_terms
            policy = Cadence(**receipt.get("cadence", {}))
            interval = policy.interval(spec, original[key], now)
            if receipt.get("retry_until"):
                interval = max(interval, moment(receipt["retry_until"]) - moment(attempted))
            if receipt:
                info["run"] = receipt["run"]
            expires = _time([r.expires for r in new])
            if not expires and last_success:
                expires = (
                    moment(last_success) + timedelta(hours=spec.crawl_interval_hours)
                ).isoformat()
        else:
            if not receipt and key in unpublished:
                receipt = unpublished[key]
                info.update(
                    attempted=receipt["attempted"],
                    run=receipt["run"],
                    checkpoint=receipt["digest"],
                    error="unpublished_batch",
                )
            attempted = receipt.get("attempted")
            error = info.get("error") or (None if receipt else "not_observed")
            complete = bool(receipt.get("complete") and not error)
            last_success = attempted if not error else None
            if not error:
                stamps.extend(p["observed"] for p in receipt["pages"])
            interval = feed_delay(config, receipt)
            expires = (
                (moment(_time(stamps)) + timedelta(hours=config["valid_hours"])).isoformat()
                if _time(stamps)
                else None
            )
        if attempted and moment(attempted) > now:
            raise ValueError("Future source attempt")
        paused = config["paused"].get(key)
        empty = bool(info.get("empty_valid") and not error)
        rejected = info.get("rejected", receipt.get("rejected"))
        repeated = (
            history.get("last_attempt") == attempted
            and history.get("reason") == error
            and bool(history)
        )
        failures = 0
        if error and attempted:
            failures = history.get("failures", 0) + int(not repeated)
            failures = max(
                failures, receipt.get("failures", 0), receipt.get("cadence", {}).get("failures", 0)
            )
        observed = [r.observed for r in old[key]]
        first = _time([history.get("first_observed"), *observed, *stamps], min)
        success = _time([history.get("last_success"), *observed, last_success])
        current = _status(
            error,
            paused=paused,
            stale=bool(expires and now >= moment(expires)),
            empty=empty,
            complete=complete,
            rejected=rejected,
        )
        info["health"] = {
            "state": current,
            "scope": scope,
            "first_observed": first,
            "last_success": success,
            "last_attempt": attempted,
            "valid_until": expires,
            "failures": failures,
            "requests": receipt.get("requests"),
            "valid": len(new) if not error else 0,
            "retained": len(retained),
            "rejected": rejected,
            "complete": complete,
            "reason": error,
            "http_status": code,
            "next_check": (moment(attempted) + interval).isoformat()
            if attempted and not paused
            else None,
            "rights": rights,
            "action": _action(current, error, code),
            **_changes(old[key], new, history, repeated, complete and not rejected, bool(previous)),
        }
        host = parse_url(info["url"]).host
        if key not in specs and host in holds:
            until, cause = holds[host]
            health = info["health"]
            health.update(hold_until=until.isoformat(), hold_source=cause)
            if not paused and (not health["next_check"] or moment(health["next_check"]) < until):
                health.update(next_check=until.isoformat(), action="hold_until_policy_allows")
