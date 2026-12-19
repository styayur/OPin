"""Registry loading and source pre-flight checks.

``sources check`` is what turns a guess into an approved entry: it looks at
robots.txt, confirms the entry URL is reachable over HTTPS, and reports the
content shape an adapter will have to handle. It never bypasses anything — a
disallowed or blocked path is reported as a reason not to enable the source.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from crawler.config import (
    EGRESS_PATH,
    POLICY_DIR,
    REGISTRY_PATH,
    build_policy,
    load_egress,
    read_json,
)
from crawler.models.source import Registry, RegistryError, SourceSpec
from crawler.security.client import FetchError, RestrictedClient
from crawler.security.urls import UnsafeURL, parse_url


@dataclass(slots=True)
class RobotRule:
    path: str
    allow: bool
    anchored: bool

    def matches(self, target: str) -> bool:
        pattern = self.path
        if "$" in pattern or "*" in pattern:
            body = pattern.rstrip("$")
            anchored_end = pattern.endswith("$")
            regex = "".join(".*" if part == "*" else re.escape(part) for part in body.split("*"))
            return re.match(regex + ("$" if anchored_end else ""), target) is not None
        return target.startswith(pattern)


@dataclass(slots=True)
class RobotGroup:
    agents: list[str] = field(default_factory=list)
    rules: list[RobotRule] = field(default_factory=list)


def parse_robots(text: str) -> list[RobotGroup]:
    groups: list[RobotGroup] = []
    current: RobotGroup | None = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        value = value.strip()
        if key == "user-agent":
            if current is None or current.rules:
                current = RobotGroup()
                groups.append(current)
            current.agents.append(value.lower())
        elif key in {"allow", "disallow"} and current is not None:
            if value == "":
                current.rules.append(RobotRule("/", allow=True, anchored=False))
            else:
                current.rules.append(
                    RobotRule(value, allow=key == "allow", anchored=value.endswith("$"))
                )
        elif key in {"crawl-delay", "request-rate", "sitemap"}:
            continue
    return groups


def robots_decision(text: str, target_path: str, user_agent_token: str) -> tuple[bool, str]:
    """RFC 9309 order: most specific matching rule wins, ties favour Allow."""
    groups = parse_robots(text)
    agent = user_agent_token.lower()
    group = next(
        (
            g
            for g in groups
            if any(a == agent or a.split("/")[0] == agent.split("/")[0] for a in g.agents)
        ),
        None,
    )
    if group is None:
        group = next((g for g in groups if "*" in g.agents), None)
    if group is None:
        return True, "no applicable group"
    candidates = [rule for rule in group.rules if rule.matches(target_path)]
    if not candidates:
        return True, "no matching rule"
    longest = max(len(r.path) for r in candidates)
    winners = [r for r in candidates if len(r.path) == longest]
    allowed = any(r.allow for r in winners)
    detail = ", ".join(("Allow" if r.allow else "Disallow") + " " + r.path for r in winners)
    return allowed, f"matched {detail} -> {'allowed' if allowed else 'disallowed'}"


def load_registry(path: Path = REGISTRY_PATH) -> Registry:
    if not path.exists():
        raise RegistryError(f"registry not found at {path}")
    try:
        return Registry.model_validate(read_json(path))
    except RegistryError:
        raise
    except Exception as exc:  # pydantic ValidationError
        raise RegistryError(_humanize(exc)) from exc


def _humanize(exc: Exception) -> str:
    lines = [f"registry rejected: {type(exc).__name__}"]
    errors = getattr(exc, "errors", None)
    if callable(errors):
        for err in errors():
            where = ".".join(str(p) for p in err.get("loc", ())) or "root"
            lines.append(f"  {where}: {err.get('msg')}")
    else:
        lines.append(str(exc))
    return "\n".join(lines)


@dataclass(slots=True)
class CheckReport:
    source_id: str
    probed: bool = False
    reachable: bool = False
    blocked: bool = False
    robots_allowed: bool | None = None
    robots_note: str = ""
    entry_status: int = 0
    media_type: str = ""
    byte_size: int = 0
    findings: list[str] = field(default_factory=list)
    review_patch: dict[str, Any] = field(default_factory=dict)

    @property
    def verdict(self) -> str:
        if self.blocked:
            return "BLOCKED"
        if not self.probed:
            # Nothing was fetched, so no claim about reachability is available.
            return "REVIEW"
        if self.robots_allowed is False:
            return "DISALLOWED"
        if self.robots_allowed is None:
            return "REVIEW"
        if not self.reachable:
            return "UNREACHABLE"
        if self.robots_allowed and self.entry_status == 200:
            return "OK"
        return "REVIEW"


def _token(user_agent: str) -> str:
    return user_agent.split("/", 1)[0].strip().lower()


def source_path_prefixes(spec: SourceSpec) -> tuple[str, ...]:
    """Detail prefixes plus wherever the reviewed entry URLs live.

    A list page is not under its own detail prefix — ``/403982/403988/index.html``
    paginates as ``index2.html``, so an index/list filename widens to its directory
    while any other filename stays exact. Nothing else on the host becomes fair game.
    """
    prefixes = set(spec.detail_path_prefixes)
    for url in spec.entry_urls:
        path = parse_url(url).path
        name = path.rsplit("/", 1)[-1]
        if name.startswith(("index", "list")) and "/" in path:
            prefixes.add(path[: path.rindex("/") + 1])
        else:
            prefixes.add(path)
    return tuple(sorted(prefixes))


def check_source(
    spec: SourceSpec,
    *,
    client: RestrictedClient | None = None,
    egress: dict | None = None,
    live: bool = True,
    user_agent: str | None = None,
) -> CheckReport:
    """Validate configuration, then optionally probe the entry URLs politely."""
    egress = egress or load_egress(EGRESS_PATH)
    report = CheckReport(source_id=spec.id)
    ua = user_agent or "opportunity-index"

    for host in spec.allowed_hosts:
        try:
            parse_url(f"https://{host}/")
        except UnsafeURL as exc:
            report.findings.append(f"host {host}: {exc}")
            report.blocked = True
    if report.blocked:
        return report

    if not live:
        report.findings.append("configuration-only check (no network)")
        return report

    report.probed = True

    owns_client = client is None
    if client is None:
        client = RestrictedClient(
            build_policy(
                set(spec.allowed_hosts),
                allowed_paths=source_path_prefixes(spec),
                egress=egress,
            ),
            max_requests=min(spec.max_requests_per_run, len(spec.entry_urls) + 2),
            requests_per_second=spec.requests_per_second,
            max_bytes=spec.max_bytes_per_response,
            user_agent=ua,
        )
    try:
        absent: list[str] = []
        for host in spec.allowed_hosts:
            robots = client.get(f"https://{host}/robots.txt")
            if robots.status in (404, 410):
                absent.append(f"{host}: HTTP {robots.status}")
                continue
            if robots.status == 200 and robots.body:
                text = robots.text()
                allowed, note = robots_decision(
                    text, parse_url(spec.entry_urls[0]).path, _token(ua)
                )
                report.robots_allowed = allowed
                report.robots_note = f"{host}: {note}"
                report.review_patch = {
                    "robots_url": f"https://{host}/robots.txt",
                    "robots_allows": allowed,
                    "robots_summary": " ".join(text.split())[:380],
                }
                break
            if robots.error in (FetchError.BLOCKED_POLICY, FetchError.ACCESS_DENIED):
                report.findings.append(f"robots.txt fetch stopped: {robots.error} {robots.detail}")
                report.blocked = True
                return report
        else:
            if absent and len(absent) == len(spec.allowed_hosts):
                # A missing file states nothing, which under RFC 9309 means no restriction.
                report.robots_allowed = True
                report.robots_note = (
                    f"no robots.txt published ({absent[0]}); absence is not a refusal"
                )
                report.review_patch = {
                    "robots_url": f"https://{spec.allowed_hosts[0]}/robots.txt",
                    "robots_allows": True,
                    "robots_summary": report.robots_note,
                }
            else:
                report.robots_note = "no robots.txt seen for any allowed host"
                report.robots_allowed = None

        if report.robots_allowed is not True:
            return report
        for url in spec.entry_urls:
            result = client.get(url)
            report.entry_status = result.status
            if result.error is None and result.body:
                report.reachable = True
                report.media_type = result.media_type
                report.byte_size = len(result.body)
                report.findings.append(
                    f"{url} -> {result.status} {result.media_type} {len(result.body)} bytes"
                )
                break
            report.findings.append(
                f"{url} -> {result.error or result.status} {result.detail}".strip()
            )
            if result.error in (FetchError.ACCESS_DENIED, FetchError.BLOCKED_POLICY):
                report.blocked = True
                break
            if result.status:
                report.reachable = False
    finally:
        if owns_client:
            client.close()
    return report


def write_policy_note(report: CheckReport, *, path: Path | None = None) -> Path:
    """Persist check output so the human review step has something to point at."""
    path = path or POLICY_DIR / f"{report.source_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_id": report.source_id,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "verdict": report.verdict,
        "reachable": report.reachable,
        "blocked": report.blocked,
        "robots_allowed": report.robots_allowed,
        "robots_note": report.robots_note,
        "entry_status": report.entry_status,
        "media_type": report.media_type,
        "byte_size": report.byte_size,
        "findings": report.findings,
        "review_patch": report.review_patch,
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return path


def approval_stub(report: CheckReport) -> dict[str, Any]:
    """The policy_review block a human must confirm before enabling a source."""
    return {
        "status": "pending",
        "reviewed_at": None,
        "reviewer": None,
        "notes": f"checked {date.today().isoformat()}: {report.verdict}; {report.robots_note}",
        **report.review_patch,
        "has_rss_or_api": None,
        "requires_login": False,
        "rate_limited": None,
        "redistribution_terms": None,
        "publisher_identity": None,
    }


__all__ = [
    "CheckReport",
    "approval_stub",
    "check_source",
    "load_registry",
    "parse_robots",
    "robots_decision",
    "source_path_prefixes",
    "write_policy_note",
]
