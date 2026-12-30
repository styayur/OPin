"""Offline assembly of previously authenticated observations into a new checked tree."""

import argparse
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from crawler.contract import DatasetV1
from crawler.receipts import fingerprint
from crawler.site import build
from crawler.sources import load_registry
from crawler.storage.db import Database
from tools.bundle import verify
from tools.nexus import build as build_index
from tools.refresh import observed_in_run, restore
from tools.score import regressions, score


def read(path):
    return json.loads(path.read_bytes())


def check_fields(data):
    dataset = DatasetV1.model_validate(data)
    misses = score(data)[2]
    issues = list(regressions(data))
    if misses or issues:
        raise ValueError(f"Field regression: {misses} {issues}")
    return dataset


def renew(db, specs, directory):
    """Bring forward only fresh observations from complete, direct source transactions."""
    batch = read(directory / "collection.json")
    data = read(directory / "opportunities.json")
    dataset = check_fields(data)
    if "audit" in batch and batch["audit"].get("candidate") != fingerprint(data):
        raise ValueError("Collection and candidate do not match")
    report = SimpleNamespace(
        mode="live", started_at=batch["started"], finished_at=batch["finished"]
    )
    start = datetime.fromisoformat(report.started_at)
    finish = datetime.fromisoformat(report.finished_at)
    if not start <= finish <= datetime.fromisoformat(data["generated_at"]) <= datetime.now(UTC):
        raise ValueError("Invalid batch interval")
    receipts = {s["source_id"]: s for s in batch["sources"]}
    if (
        sorted(receipts) != sorted(batch["expected_sources"])
        or len(receipts) != len(batch["sources"])
        or batch["lost"]
    ):
        raise ValueError("Invalid batch coverage")
    if set(receipts) - specs.keys():
        raise ValueError("Unregistered source")
    accepted = set()
    for key, receipt in receipts.items():
        if receipt["rolled_back"]:
            continue
        if (
            receipt["error"]
            or receipt["rejected"]
            or receipt["failed_details"]
            or receipt["parser_failures"]
            or not receipt["discovered"]
            or receipt["egress_mode"] != "direct"
            or not 0 < receipt["requests"] <= specs[key].max_requests_per_run
        ):
            raise ValueError("Invalid direct receipt")
        accepted.add(key)
    if not accepted:
        raise ValueError("No successful sources")
    retained = set()
    for item in dataset.items:
        sid = item.source.source_id
        if sid not in accepted:
            continue
        prior = db.get_opportunity(item.id)
        if not prior or prior.source.source_id != sid:
            raise ValueError("New records require a new regression baseline")
        if not observed_in_run(item, prior.verification.reviewed_at, report, specs[sid]):
            continue
        if "audit" in batch:
            proof = batch["audit"]["sources"][sid]["observations"][item.id]
            if (
                datetime.fromisoformat(proof["observed"]) != item.verification.reviewed_at
                or proof["precision"] != item.date_precision
                or proof["evidence"]
                != fingerprint(item.verification.model_dump(mode="json")["field_evidence"])
            ):
                raise ValueError("Missing or inconsistent record receipt")
        if item.id in data["coarse_dates"]:
            for field, value in data["coarse_dates"][item.id].items():
                if prior.date_precision.get(field) not in {"month", "year"} or not getattr(
                    prior, field
                ).isoformat().startswith(value):
                    raise ValueError("Coarse date changed")
                setattr(item, field, getattr(prior, field))
        db.upsert_opportunity(item, publishable=True, source_id=sid)
        retained.add(item.id)
    required = set(batch["expected_active"]) | set(batch["expected_details"])
    if any(uid.rsplit("-", 1)[0] in accepted and uid not in retained for uid in required):
        raise ValueError("Missing active or pending record")
    for sid in accepted:
        row = dict(db.source_row(sid))
        if row.get("last_run_at") and datetime.fromisoformat(row["last_run_at"]) > start:
            raise ValueError("Out-of-order source attempt")
        row.update(
            last_run_at=batch["finished"], health="fresh", consecutive_failures=0, last_error=None
        )
        db.upsert_source(row)
    last = db.get_meta("last_live_at")
    if not last or datetime.fromisoformat(last) < finish:
        db.set_meta("last_live_at", batch["finished"])
    return sorted(retained)


def assemble(site, output, legacy, feeds):
    if site.resolve() in output.resolve().parents:
        raise ValueError("Use a separate staging directory")
    shutil.copytree(site, output)
    with TemporaryDirectory() as temp:
        db = Database(Path(temp) / "assembly.db")
        try:
            specs = {spec.id: spec for spec in load_registry().enabled_sources()}
            restore(db, site, specs.values())
            before = {item.id for item in db.iter_opportunities(publishable_only=True)}
            last = read(site / "data/status.json")["last_run"]
            for key in ("last_live_at", "last_replay_at"):
                if last.get(key):
                    db.set_meta(key, last[key])
            for uid, reason in read(Path("sources/held.json")).items():
                if uid not in before:
                    db.quarantine(uid, reason)
            for folder in legacy:
                print(folder.name, renew(db, specs, folder))
            build(db, output)
            result = read(output / "data/opportunities.json")
            if before != {r["id"] for r in result["items"]}:
                raise ValueError("Horizon record identity changed")
            check_fields(result)
        finally:
            db.close()
    build_index(output, feeds, datetime.now(UTC))
    verify(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--site", type=Path, default=Path("docs"))
    parser.add_argument("--legacy", type=Path, action="append", default=[])
    parser.add_argument("--feeds", type=Path, action="append", default=[])
    args = parser.parse_args()
    assemble(args.site, args.output, args.legacy, args.feeds)
