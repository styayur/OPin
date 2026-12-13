"""Filesystem layout and machine-level egress configuration."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from crawler.security.network import GuardPolicy, parse_cidrs

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCES_DIR = PROJECT_ROOT / "sources"
REGISTRY_PATH = SOURCES_DIR / "registry.json"
EGRESS_PATH = SOURCES_DIR / "egress.json"
POLICY_DIR = SOURCES_DIR / "policies"
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "private" / "opportunity-index.sqlite3"
EVIDENCE_DIR = DATA_DIR / "private" / "pages"
PUBLIC_DIR = DATA_DIR / "public"
FIXTURES_DIR = DATA_DIR / "fixtures"
WEB_DATA_DIR = PROJECT_ROOT / "web" / "src" / "data"
SCHEMA_VERSION = 1


class ConfigError(RuntimeError):
    pass


def read_json(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"missing required file: {path.relative_to(PROJECT_ROOT)}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ConfigError(f"{path.name} must contain an object")
    return payload


def load_egress(path: Path = EGRESS_PATH) -> dict:
    """Local network-egress allowances. Missing file means the strict default."""
    if not path.exists():
        return {"tunnel_ranges": [], "reason": "strict default", "residual_risk": "none"}
    payload = read_json(path)
    ranges = payload.get("tunnel_ranges") or []
    if not isinstance(ranges, list) or not all(isinstance(r, str) for r in ranges):
        raise ConfigError("egress.tunnel_ranges must be a list of CIDR strings")
    return {
        "tunnel_ranges": ranges,
        "reason": payload.get("reason") or "undeclared",
        "residual_risk": payload.get("residual_risk") or "undeclared",
        "source_review_exempt": bool(payload.get("source_review_exempt", False)),
    }


def build_policy(
    allowed_hosts: set[str] | frozenset[str],
    *,
    allowed_paths: tuple[str, ...] = (),
    egress: dict | None = None,
) -> GuardPolicy:
    egress = egress if egress is not None else load_egress()
    return GuardPolicy(
        allowed_hosts=frozenset(h.lower() for h in allowed_hosts),
        allowed_paths=tuple(allowed_paths),
        tunnel_ranges=parse_cidrs(egress["tunnel_ranges"]),
    )


def ensure_dirs() -> None:
    for path in (DATA_DIR / "private", PUBLIC_DIR, EVIDENCE_DIR, WEB_DATA_DIR):
        path.mkdir(parents=True, exist_ok=True)


def python_is_supported() -> tuple[bool, str]:
    # The floor is 3.12, but this runs on an older interpreter too, which is the case
    # the check exists to report.
    if sys.version_info < (3, 12):  # noqa: UP036
        return False, f"Python 3.12+ required, found {sys.version.split()[0]}"
    return True, sys.version.split()[0]


__all__ = [
    "DATA_DIR",
    "DB_PATH",
    "EGRESS_PATH",
    "EVIDENCE_DIR",
    "FIXTURES_DIR",
    "PROJECT_ROOT",
    "PUBLIC_DIR",
    "REGISTRY_PATH",
    "SCHEMA_VERSION",
    "ConfigError",
    "build_policy",
    "ensure_dirs",
    "load_egress",
    "python_is_supported",
    "read_json",
]
