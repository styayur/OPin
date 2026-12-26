"""Offline field selection and incident review. Never publish or promote a v1 row."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from crawler.continuity import health, select_reviewed
from crawler.facts import Ledger
from crawler.publish import write_atomic
from crawler.sources import load_registry
from tools.veritas import review


def receipt(folder):
    state = json.loads((folder / "run.json").read_bytes())
    archive = folder / "cadence.zip"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if (
        state["ticket"] != folder.name
        or state["status"] != "completed"
        or state["verified"]["cadence"] != "sha256:" + digest
    ):
        raise ValueError("Ticket or archive mismatch")
    with ZipFile(archive) as files:
        if files.namelist().count("collection.json") != 1:
            raise ValueError("Missing or ambiguous collection")
        if files.getinfo("collection.json").file_size > 1_000_000:
            raise ValueError("Oversize collection")
        collection = json.loads(files.read("collection.json"))
    return state, collection


def check_coverage(batch):
    """Legacy summaries cannot establish a successful item-level recovery."""
    if "observed" not in batch:
        return set()
    start = datetime.fromisoformat(batch["started"])
    end = datetime.fromisoformat(batch["finished"])
    seen = batch["observed"]
    expected = set(batch["expected_active"]) | set(batch["expected_details"])
    if (
        set(seen) - expected
        or any(not start <= datetime.fromisoformat(t) <= end for t in seen.values())
        or any(
            set(batch["expected_" + group]) - seen.keys() != set(batch["missing_" + group])
            for group in ("active", "details")
        )
    ):
        raise ValueError("Contradictory detail receipt")
    return set(seen)


def assess(db, data, previous, held, prior_held, attempts, now):
    specs = load_registry().enabled_sources()
    latest, history, runs = {}, [], set()
    for state, batch in sorted(
        attempts, key=lambda pair: datetime.fromisoformat(pair[1]["finished"])
    ):
        stamp = datetime.fromisoformat(batch["finished"])
        if (
            stamp > now
            or datetime.fromisoformat(batch["started"]) > stamp
            or state["id"] in runs
            or batch["lost"]
            or not batch["sources"]
        ):
            raise ValueError("Invalid batch or lost data")
        runs.add(state["id"])
        stats = health(data, previous, held, prior_held, batch["sources"], specs)
        if "expected_sources" in batch and sorted(batch["expected_sources"]) != sorted(
            stats["sources"]
        ):
            raise ValueError("Missing or unexpected source receipt")
        observed = check_coverage(batch)
        pending = set(batch["missing_active"]) | set(batch.get("missing_details", []))
        if any(uid.rsplit("-", 1)[0] not in stats["sources"] for uid in pending | observed):
            raise ValueError("Unattributed missing item")
        for row in batch["sources"]:
            sid = row["source_id"]
            if row["requests"] and row["egress_mode"] != "direct":
                raise ValueError("Unverified egress")
            source = stats["sources"][sid]
            latest[sid] = dict(
                **source,
                run=state["id"],
                attempted=stamp.isoformat(),
                detail_coverage="reported" if "observed" in batch else "unknown",
                observed=sorted(uid for uid in observed if uid.rsplit("-", 1)[0] == sid),
                pending=sorted(uid for uid in pending if uid.rsplit("-", 1)[0] == sid),
                error=row.get("fetch_error") or row["error"],
            )
        history.append(
            dict(
                run=state["id"],
                sha=state["sha"],
                workflow=state["workflow"],
                build=state["build"],
                review=state["review"],
                published=state["published"],
                requests=stats["requests"],
                budget=stats["budget"],
                sources=stats["sources"],
            )
        )
    # Legacy receipts cannot prove that a missing detail was reached.
    for item in data["items"]:
        sid = item["source"]["source_id"]
        if (
            sid in latest
            and item["source"]["health"] == "unavailable"
            and item["id"] not in latest[sid]["observed"]
            and item["id"] not in latest[sid]["pending"]
        ):
            latest[sid]["pending"].append(item["id"])
    failures = {sid for sid, row in latest.items() if not row["collected"] or not row["parsed"]}
    isolated = {uid for row in latest.values() for uid in row["pending"]}
    snapshot = health(data, previous, held, prior_held, [], specs, assessed=now)
    missing_sources = {spec.id for spec in specs} - latest.keys()
    issues = {(r["item"], r["field"]): set(r["issues"]) for r in review(db, data, now)}
    current, stale, queue = select_reviewed(
        db, issues, now=now, failures=failures | missing_sources, isolated=isolated
    )
    return dict(
        assessed=now.isoformat(),
        published=False,
        snapshot=snapshot,
        attempts=history,
        latest=latest,
        failed_sources=sorted(failures),
        isolated_items=sorted(isolated),
        missing_sources=sorted(missing_sources),
        current=[current[k].model_dump(mode="json") for k in sorted(current)],
        stale=[stale[k].model_dump(mode="json") for k in sorted(stale)],
        review_queue=[dict(item=k[0], field=k[1], reasons=sorted(queue[k])) for k in sorted(queue)],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("tickets", type=Path, nargs="+")
    parser.add_argument("--data", type=Path, default=Path("docs/data/opportunities.json"))
    parser.add_argument("--held", type=Path, default=Path("sources/held.json"))
    args = parser.parse_args()
    if not args.ledger.is_file() or args.output.exists():
        raise ValueError("Expected existing ledger and new report")
    attempts = [receipt(folder) for folder in args.tickets]
    db = Ledger(args.ledger)
    try:
        result = assess(
            db,
            json.loads(args.data.read_bytes()),
            json.loads(Path("docs/data/opportunities.json").read_bytes()),
            json.loads(args.held.read_bytes()),
            json.loads(Path("sources/held.json").read_bytes()),
            attempts,
            datetime.now(UTC),
        )
        write_atomic(args.output, json.dumps(result, ensure_ascii=False, indent=2))
        print(
            json.dumps(
                {k: len(result[k]) for k in ("attempts", "current", "stale", "review_queue")}
            )
        )
        return int(
            any(
                result[k]
                for k in ("failed_sources", "isolated_items", "missing_sources", "review_queue")
            )
        )
    finally:
        db.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
