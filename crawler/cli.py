"""Command line entry point. Non-interactive: every path exits with a code.

Phase 1 ships the inspection and governance surface — environment, egress,
registry, policy review and validation. Collection, export and portal build
arrive with the adapters that feed them, so no command here pretends to have
data it cannot produce yet.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys

from crawler import __version__
from crawler.brand import BRAND, as_dict
from crawler.brand import user_agent as brand_user_agent
from crawler.config import (
    DB_PATH,
    EGRESS_PATH,
    REGISTRY_PATH,
    ConfigError,
    build_policy,
    ensure_dirs,
    load_egress,
    python_is_supported,
)
from crawler.models.source import Registry, RegistryError
from crawler.security.client import RestrictedClient, UnsafeConfigurationError
from crawler.security.network import BlockedTarget
from crawler.security.urls import UnsafeURL
from crawler.sources import (
    CheckReport,
    check_source,
    load_registry,
    source_path_prefixes,
    write_policy_note,
)

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_UNSAFE_CONFIG = 3
EXIT_UNAVAILABLE = 4


def _emit(payload: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def _fail(message: str, code: int = EXIT_FAILURE) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


# ------------------------------------------------------------- status ----


def command_status(args: argparse.Namespace) -> int:
    from crawler.storage.db import Database

    ok_python, python_note = python_is_supported()
    egress = load_egress()
    payload: dict = {
        "brand": as_dict(),
        "version": __version__,
        "user_agent": brand_user_agent(),
        "python": {"required": ">=3.12", "found": python_note, "ok": ok_python},
        "paths": {
            "registry": str(REGISTRY_PATH.relative_to(REGISTRY_PATH.parent.parent)),
            "egress": str(EGRESS_PATH.name),
            "database": str(DB_PATH.name),
        },
        "egress": {
            "tunnel_ranges": egress["tunnel_ranges"],
            "reason": egress["reason"],
            "residual_risk": egress["residual_risk"],
        },
    }

    registry, registry_error = _registry_or_error()
    if registry_error:
        payload["registry"] = {"error": registry_error}
    else:
        enabled = registry.enabled_sources()
        payload["registry"] = {
            "total": len(registry.sources),
            "enabled": len(enabled),
            "by_review": _count_by(s.policy_review.status for s in registry.sources),
            "by_adapter": _count_by(s.adapter for s in enabled),
        }

    if DB_PATH.exists():
        db = Database(DB_PATH)
        try:
            db.init_schema()
            last = db.last_run()
            payload["database"] = {
                "records": db.count(),
                "publishable": db.count(publishable_only=True),
                "quarantined": len(db.quarantined()),
                "sources": len(db.source_rows()),
                "last_run": None if last is None else dict(last),
            }
        finally:
            db.close()
    else:
        payload["database"] = {"error": "no database yet; run 'opindex init'"}

    _emit(payload, args.json)
    if not args.json:
        _print_status(payload)
    if not ok_python:
        return _fail(python_note, EXIT_UNSAFE_CONFIG)
    return EXIT_OK


def _count_by(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items()))


def _print_status(payload: dict) -> None:
    brand = payload["brand"]
    print(f"{brand['productName']} v{payload['version']} — {brand['tagline']}")
    print(f"  python     : {payload['python']['found']} (needs {payload['python']['required']})")
    print(f"  user agent : {payload['user_agent']}")
    registry = payload.get("registry", {})
    if "error" in registry:
        print(f"  registry   : {registry['error']}")
    else:
        print(
            f"  registry   : {registry['enabled']} enabled of {registry['total']} "
            f"({registry['by_review']})"
        )
    database = payload.get("database", {})
    if "error" in database:
        print(f"  database   : {database['error']}")
    else:
        print(
            f"  database   : {database['records']} records, "
            f"{database['publishable']} publishable, {database['quarantined']} quarantined"
        )
    ranges = payload["egress"]["tunnel_ranges"]
    print(f"  egress     : tunnel_ranges={ranges or '[] (strict)'}")
    if ranges:
        print(f"               {payload['egress']['residual_risk'][:100]}")


def command_init(args: argparse.Namespace) -> int:
    ensure_dirs()
    from crawler.storage.db import Database

    db = Database(DB_PATH)
    db.init_schema()
    db.close()
    print(f"initialized {DB_PATH}")
    return EXIT_OK


# ------------------------------------------------------------ sources ----


def _registry_or_error() -> tuple[Registry | None, str | None]:
    try:
        return load_registry(REGISTRY_PATH), None
    except (ConfigError, RegistryError, UnsafeURL, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def command_sources_list(args: argparse.Namespace) -> int:
    registry, error = _registry_or_error()
    if registry is None:
        return _fail(error or "registry unavailable", EXIT_UNSAFE_CONFIG)
    rows = [
        {
            "id": s.id,
            "name": s.name,
            "enabled": s.enabled,
            "adapter": s.adapter,
            "grade": s.expected_grade,
            "review": s.policy_review.status,
            "robots_allows": s.policy_review.robots_allows,
            "hosts": ",".join(s.allowed_hosts),
            "entries": len(s.entry_urls),
            "interval_h": s.crawl_interval_hours,
        }
        for s in registry.sources
    ]
    _emit({"sources": rows, "total": len(rows)}, args.json)
    if not args.json:
        if not rows:
            print("registry is empty")
        else:
            header = f"{'id':<18}{'en':<4}{'adapter':<14}{'gr':<4}{'review':<14}{'robots':<8}hosts"
            print(header)
            print("-" * len(header))
            for r in rows:
                robots = {True: "allow", False: "deny", None: "unknown"}[r["robots_allows"]]
                print(
                    f"{r['id']:<18}{('y' if r['enabled'] else 'n'):<4}{r['adapter']:<14}"
                    f"{r['grade']:<4}{r['review']:<14}{robots:<8}{r['hosts']}"
                )
    return EXIT_OK


def _select(registry: Registry, source_id: str | None) -> list:
    if source_id:
        found = registry.get(source_id)
        return [found] if found else []
    return list(registry.sources)


def command_sources_check(args: argparse.Namespace) -> int:
    registry, error = _registry_or_error()
    if registry is None:
        return _fail(error or "registry unavailable", EXIT_UNSAFE_CONFIG)
    targets = _select(registry, args.source)
    if not targets:
        return _fail(f"no source matched {args.source!r}", EXIT_USAGE)

    live = not args.offline
    worst = EXIT_OK
    for s in targets:
        report, note = _run_check(s, live=live)
        print(f"{s.id:<20} {report.verdict:<12} {note}")
        for finding in report.findings[:4]:
            print(f"{'':<21}- {finding}")
        if args.notes:
            path = write_policy_note(report)
            print(f"{'':<21}policy note -> {path.name}")
        if report.verdict == "BLOCKED":
            worst = max(worst, EXIT_UNAVAILABLE)
        elif report.verdict in ("UNREACHABLE", "DISALLOWED"):
            worst = max(worst, EXIT_UNAVAILABLE)
    if not live:
        print("(offline: no packets were sent; reachability is unverified)")
    return worst


def _run_check(source, *, live: bool) -> tuple[CheckReport, str]:
    if not live:
        return check_source(source, live=False), "configuration only"
    policy = build_policy(
        set(source.allowed_hosts),
        allowed_paths=source_path_prefixes(source),
        egress=load_egress(),
    )
    client = RestrictedClient(
        policy,
        max_requests=source.max_requests_per_run,
        requests_per_second=source.requests_per_second,
        max_bytes=source.max_bytes_per_response,
        user_agent=brand_user_agent(),
    )
    try:
        report = check_source(source, client=client, live=True, user_agent=brand_user_agent())
    finally:
        client.close()
    return report, f"egress={client.egress_mode()}"


# --------------------------------------------------------------- net ----


def command_net_probe(args: argparse.Namespace) -> int:
    """Resolve and classify an approved source's hosts without fetching a page."""
    registry, error = _registry_or_error()
    if registry is None:
        return _fail(error or "registry unavailable", EXIT_UNSAFE_CONFIG)
    source = registry.get(args.source)
    if source is None:
        return _fail(
            f"unknown source {args.source!r}; only registered hosts may be probed", EXIT_USAGE
        )

    from crawler.security.network import filter_addresses

    egress = load_egress()
    policy = build_policy(
        set(source.allowed_hosts),
        allowed_paths=source_path_prefixes(source),
        egress=egress,
    )
    payload = {"source": source.id, "tunnel_ranges": egress["tunnel_ranges"], "hosts": {}}
    blocked = False
    for host in source.allowed_hosts:
        try:
            kept = filter_addresses(host, 443, policy)
            addresses = {s[4][0] for s in kept}
            payload["hosts"][host] = {
                "accepted": sorted(addresses),
                "verdicts": [policy.classify(ipaddress.ip_address(a)) for a in sorted(addresses)],
            }
        except (BlockedTarget, OSError) as exc:
            payload["hosts"][host] = {"error": str(exc)}
            blocked = True
    _emit(payload, args.json)
    if not args.json:
        for host, detail in payload["hosts"].items():
            if "error" in detail:
                print(f"{host:<28} blocked: {detail['error'][:80]}")
            else:
                pinned = list(zip(detail["accepted"], detail["verdicts"], strict=False))
                print(f"{host:<28} {pinned}")
    return EXIT_UNAVAILABLE if blocked else EXIT_OK


# ---------------------------------------------------------- validate ----


def command_validate(args: argparse.Namespace) -> int:
    registry, error = _registry_or_error()
    if registry is None:
        return _fail(error or "registry unavailable", EXIT_UNSAFE_CONFIG)
    problems: list[str] = []
    for s in registry.sources:
        if s.enabled and s.policy_review.status != "approved":
            problems.append(f"{s.id}: enabled without approval")
        if s.enabled and not s.detail_path_prefixes:
            problems.append(f"{s.id}: enabled with no detail path prefixes")

    invalid = 0
    checked = 0
    if DB_PATH.exists() and not args.registry_only:
        from crawler.storage.db import Database

        db = Database(DB_PATH)
        try:
            for opp_id, blob in db.iter_canonical():
                checked += 1
                try:
                    _revalidate(blob)
                except ValueError as exc:
                    invalid += 1
                    problems.append(f"{opp_id}: {exc}")
        finally:
            db.close()

    _emit(
        {
            "registry_sources": len(registry.sources),
            "records_checked": checked,
            "invalid": invalid,
            "problems": problems,
            "ok": not problems,
        },
        args.json,
    )
    if not args.json:
        print(f"registry: {len(registry.sources)} sources; records checked: {checked}")
        for problem in problems[:30]:
            print(f"  ! {problem}")
        print("validation: PASS" if not problems else f"validation: {len(problems)} problem(s)")
    return EXIT_OK if not problems else EXIT_FAILURE


def _revalidate(blob: str) -> None:
    from crawler.models.opportunity import Opportunity

    Opportunity.model_validate_json(blob)


# ------------------------------------------------------------- crawl ----


def command_crawl(args: argparse.Namespace) -> int:
    registry, error = _registry_or_error()
    if registry is None:
        return _fail(error or "registry unavailable", EXIT_UNSAFE_CONFIG)
    specs = [s for s in _select(registry, args.source) if s.enabled]
    if not specs:
        return _fail("no enabled source matches the request", EXIT_USAGE)

    from crawler.pipeline import run
    from crawler.storage.db import Database

    ensure_dirs()
    db = Database(DB_PATH)
    try:
        report = run(specs, db, mode="offline" if args.offline else "live", limit=args.limit)
    finally:
        db.close()

    _emit(report.as_dict(), args.json)
    if not args.json:
        for outcome in report.outcomes:
            flag = "!" if outcome.error else " "
            print(
                f"{flag} {outcome.source_id:<14} read {outcome.discovered:>3}  "
                f"new {outcome.inserted:>3}  upd {outcome.updated:>3}  "
                f"same {outcome.unchanged:>3}  held {outcome.quarantined:>3}"
                + (f"  ({outcome.error})" if outcome.error else "")
            )
        totals = report.totals
        print(
            f"run {report.run_id}: {totals['discovered']} read, {totals['inserted']} new, "
            f"{totals['updated']} updated, {totals['quarantined']} held back, "
            f"{totals['requests']} requests, egress={report.egress_mode}"
        )
    return EXIT_FAILURE if report.failed else EXIT_OK


# ------------------------------------------------------------ export ----


def command_export(args: argparse.Namespace) -> int:
    from pathlib import Path

    from crawler.site import build
    from crawler.storage.db import Database

    if not DB_PATH.exists():
        return _fail("no database yet — run `opindex crawl` first", EXIT_UNAVAILABLE)
    out = Path(args.out)
    ensure_dirs()
    db = Database(DB_PATH)
    try:
        summary = build(db, out, site_url=args.site_url)
    finally:
        db.close()

    _emit({"output": str(out), **summary}, args.json)
    if not args.json:
        counts = summary["counts"]
        print(
            f"{out}: {summary['pages']} pages for {summary['records']} records "
            f"({counts['open_or_upcoming']} open, {counts['with_stated_deadline']} dated, "
            f"{counts['quarantined']} held back) from {counts['sources']} sources"
        )
    return EXIT_OK


# ------------------------------------------------------------- build ----


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="opindex",
        description=f"{BRAND.product_name} — public calls with traceable evidence",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    from crawler.agent import register

    sub = parser.add_subparsers(dest="command", required=True)
    register(sub)

    status = sub.add_parser("status", help="environment, egress, registry and database summary")
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=command_status)

    init = sub.add_parser("init", help="create the data directories and database schema")
    init.set_defaults(func=command_init)

    sources = sub.add_parser("sources", help="inspect and review the approved source registry")
    sources_sub = sources.add_subparsers(dest="subcommand", required=True)
    listing = sources_sub.add_parser("list", help="show configured sources")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=command_sources_list)
    checking = sources_sub.add_parser(
        "check", help="validate configuration and, unless --offline, probe politely"
    )
    checking.add_argument("--source", help="limit to one source id")
    checking.add_argument("--offline", action="store_true", help="configuration check only")
    checking.add_argument("--notes", action="store_true", help="write sources/policies/<id>.md")
    checking.set_defaults(func=command_sources_check)

    net = sub.add_parser("net", help="egress diagnostics")
    net_sub = net.add_subparsers(dest="subcommand", required=True)
    probe = net_sub.add_parser("probe", help="resolve and classify one registered source")
    probe.add_argument("--source", required=True)
    probe.add_argument("--json", action="store_true")
    probe.set_defaults(func=command_net_probe)

    crawl = sub.add_parser("crawl", help="collect from approved sources into the local index")
    crawl.add_argument("--source", help="limit to one source id")
    crawl.add_argument("--offline", action="store_true", help="rebuild from data/fixtures only")
    crawl.add_argument("--limit", type=int, help="cap the rows read per listing page")
    crawl.add_argument("--json", action="store_true")
    crawl.set_defaults(func=command_crawl)

    export = sub.add_parser("export", help="write the static portal and the open feeds")
    export.add_argument("--out", default="docs", help="directory to publish into")
    export.add_argument("--site-url", default="", help="absolute base for feed links")
    export.add_argument("--json", action="store_true")
    export.set_defaults(func=command_export)

    validate = sub.add_parser("validate", help="check the registry and stored records")
    validate.add_argument("--registry-only", action="store_true")
    validate.add_argument("--json", action="store_true")
    validate.set_defaults(func=command_validate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except UnsafeConfigurationError as exc:
        return _fail(f"unsafe configuration: {exc}", EXIT_UNSAFE_CONFIG)
    except ConfigError as exc:
        return _fail(str(exc), EXIT_UNSAFE_CONFIG)
    except BlockedTarget as exc:
        return _fail(f"blocked by egress policy: {exc}", EXIT_UNAVAILABLE)
    except KeyboardInterrupt:
        return _fail("interrupted", EXIT_FAILURE)
    except OSError as exc:  # pragma: no cover - path/permission problems
        return _fail(f"{type(exc).__name__}: {exc}", EXIT_FAILURE)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
