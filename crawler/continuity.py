"""Budget-aware scheduling, independent selection and health for reviewed facts."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from crawler.facts import diff

ACTIVE = {"open", "rolling", "upcoming"}


@dataclass(frozen=True)
class Cadence:
    failures: int = 0
    unchanged: int = 0
    recovery: int = 0

    def __post_init__(self):
        for n, limit in [(self.failures, 4), (self.unchanged, 12), (self.recovery, 3)]:
            if type(n) is not int or not 0 <= n <= limit:
                raise ValueError("Invalid cadence checkpoint")

    def observe(self, outcome):
        if outcome.error or outcome.rejected or not outcome.discovered:
            return Cadence(failures=min(4, self.failures + 1))
        if self.failures:
            return Cadence(recovery=self.failures - 1)
        quiet = outcome.unchanged == outcome.discovered
        return Cadence(
            unchanged=min(12, self.unchanged + 1) if quiet else 0,
            recovery=max(0, self.recovery - 1),
        )

    def interval(self, spec, records, now):
        minimum = timedelta(hours=spec.crawl_interval_hours)
        if self.failures or self.recovery:
            return minimum * 2 ** max(self.failures, self.recovery)
        if any(urgent(record, now) for record in records):
            return minimum
        closed = bool(records) and all(
            o.status in {"closed", "archived", "cancelled"} for o in records
        )
        return minimum * min(4, 1 + int(closed) + self.unchanged // 3)


def urgent(record, now):
    if record.status not in ACTIVE:
        return False
    local = now.astimezone(ZoneInfo(record.timezone or "UTC")).date()
    for key in ("registration_opens_at", "registration_deadline", "submission_deadline"):
        when = getattr(record, key)
        if isinstance(when, datetime):
            when = when.astimezone(ZoneInfo(record.timezone or "UTC")).date()
        if isinstance(when, date) and -1 <= (when - local).days <= 7:
            return True
    return False


def update_cadence(state, report, specs):
    policies = {spec.id: spec for spec in specs}
    history = dict(state.get("cadence", {}))
    seen = set()
    for outcome in report.outcomes:
        source = outcome.source_id
        cap = policies[source].max_requests_per_run
        if source in seen or outcome.requests > cap or outcome.requests < 0:
            raise ValueError("Duplicate receipt or request budget violation")
        seen.add(source)
        history[source] = asdict(Cadence(**history.get(source, {})).observe(outcome))
    if seen != set(policies):
        raise ValueError("Missing receipt")
    state["cadence"] = history


def projection(ledger, keys, observations, *, now, failures=(), isolated=()):
    """Project facts only from the trusted ledger. No blind copying from the incoming run."""
    issues = {}
    for key in set(keys) | set(observations):
        new = observations.get(key)
        if not new:
            issues[key] = {"missing"}
            continue
        if (new.item, new.field) != key:
            raise ValueError("Wrong identity")
        old, _ = ledger.resolve(*key, valid=now, known=now)
        issues[key] = diff(old, new, now)
    return select_reviewed(ledger, issues, now=now, failures=failures, isolated=isolated)


def select_reviewed(ledger, issues, *, now, failures=(), isolated=()):
    current, queue, stale = {}, {}, {}
    for key, changes in issues.items():
        item, field = key
        old, flags = ledger.resolve(item, field, valid=now, known=now)
        if old and not flags:
            current[key] = old
        elif old:
            stale[key] = old
        reasons = changes | flags
        if item.rsplit("-", 1)[0] in failures:
            reasons.add("source_failure")
        if item in isolated:
            reasons.add("item_conflict")
        if reasons:
            queue[key] = reasons
    return current, stale, queue


def health(payload, previous, held, prior_held, receipts, specs, *, assessed=None):
    """Measure the current snapshot without inferring publication from a successful build."""
    rows = payload["items"]
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows) or not ids or ids & set(held) or payload["schema_version"] != 1:
        raise ValueError("Invalid snapshot")
    if not {row["id"] for row in previous["items"]} <= ids:
        raise ValueError("Unexplained loss")
    if not set(prior_held) <= set(held) | ids:
        raise ValueError("Missing quarantine history")
    active = [o for o in rows if o["status"] in ACTIVE]
    built = datetime.fromisoformat(payload["generated_at"])
    if built.tzinfo is None or (assessed is not None and built > assessed):
        raise ValueError("Invalid snapshot time")
    as_of = assessed or built.astimezone(UTC)
    limits = {s.id: s for s in specs}
    covered = 0
    for row in active:
        source = row["source"]
        verified = source["last_verified_at"]
        if verified:
            age = as_of - datetime.fromisoformat(verified)
            if (
                timedelta()
                <= age
                < timedelta(hours=limits[source["source_id"]].crawl_interval_hours)
                and source["health"] == "fresh"
                and verified == row["verification"]["reviewed_at"] == source["last_seen_at"]
            ):
                covered += 1
    budget = 0
    spent = 0
    sources = {}
    for receipt in receipts:
        sid = receipt["source_id"]
        cap = limits[sid].max_requests_per_run
        if (
            sid in sources
            or type(receipt["requests"]) is not int
            or not 0 <= receipt["requests"] <= cap
        ):
            raise ValueError("Invalid collection receipt")
        spent += receipt["requests"]
        budget += cap
        collected = bool(
            receipt["requests"]
            and receipt["egress_mode"] == "direct"
            and not receipt.get("fetch_error")
        )
        parsed = bool(
            collected
            and receipt["discovered"]
            and not receipt["rejected"]
            and not receipt["error"]
            and not receipt.get("failed_details")
            and not receipt.get("parser_failures")
            and not receipt.get("rolled_back")
        )
        sources[sid] = dict(
            collected=collected,
            parsed=parsed,
            requests=receipt["requests"],
            cap=cap,
            held=receipt["quarantined"],
        )
    return dict(
        requests=spent,
        budget=budget,
        sources=sources,
        active=len(active),
        covered=covered,
        title_duplicates=len(rows) - len({row["title_norm"] for row in rows}),
        unknown=sum(row["status"] == "unknown" for row in rows),
        held=len(held),
        recovered=len(set(prior_held) & ids),
        published=None,
        false_positives=None,
        false_negatives=None,
        discovery_latency=None,
    )
