"""Build an isolated candidate in a disposable CI checkout. Never push or deploy."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from crawler.models.opportunity import DATE_FIELDS, Opportunity
from crawler.pipeline import run
from crawler.site import build
from crawler.sources import load_registry
from crawler.storage.db import Database


def restore(db, site, specs):
    payload = json.loads((site / "data/opportunities.json").read_text(encoding="utf-8"))
    status = json.loads((site / "data/status.json").read_text(encoding="utf-8"))
    if not payload.get("software_version", "").startswith("0.2."):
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
        db.upsert_opportunity(record, publishable=True, source_id=record.source.source_id)
    return prior


def main():
    site = Path("docs")
    specs = load_registry().enabled_sources()
    with TemporaryDirectory() as folder:
        db = Database(Path(folder) / "candidate.sqlite3")
        try:
            prior = restore(db, site, specs)
            now = datetime.now(UTC)
            due = []
            for spec in specs:
                stamp = prior.get(spec.id, {}).get("last_run_at")
                if not stamp or now - datetime.fromisoformat(stamp) >= timedelta(
                    hours=spec.crawl_interval_hours
                ):
                    due.append(spec)
            if not due:
                print("No sources due")
                return
            count = db.count(publishable_only=True)
            report = run(due, db)
            if report.failed or db.count(publishable_only=True) < count * 0.85:
                raise ValueError("Failed collection or unexpected drop in coverage")
            summary = build(db, site)
            print(summary)
            if not summary["counts"]["verified_open"] or any(o.error for o in report.outcomes):
                raise ValueError("Incomplete refresh. Keep prior deployment.")
        finally:
            db.close()


if __name__ == "__main__":
    main()
