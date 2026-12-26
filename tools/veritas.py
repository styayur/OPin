"""Compare v1 observations against independent adjudications without learning from input."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from crawler.facts import Fact, Ledger, diff
from crawler.record import stable_id
from crawler.sources import load_registry

BASELINE = Path("sources/veritas.json")


def references():
    reference = json.loads(BASELINE.read_bytes())
    approved = {s.id: s for s in load_registry().enabled_sources()}
    expected = [Fact.model_validate(raw) for raw in reference["facts"]]
    keys = {(fact.item, fact.field) for fact in expected}
    if not keys or len(keys) != len(expected):
        raise ValueError("Empty or duplicate adjudications")
    for fact in expected:
        sid = fact.item.rsplit("-", 1)[0]
        if fact.url not in approved[sid].entry_urls or stable_id(sid, fact.url) != fact.item:
            raise ValueError("Unapproved baseline origin")
        if fact.field == "registration_deadline":
            local = datetime.strptime(
                fact.excerpt, "Before %d/%m/%Y at %H:%M (Geneva Time)"
            ).replace(tzinfo=ZoneInfo("Europe/Zurich"))
            if (
                hashlib.sha256(fact.excerpt.encode()).hexdigest() != fact.digest
                or local.isoformat() != fact.value
            ):
                raise ValueError("Deadline disagrees with its citation")
        elif fact.field != "eligibility":
            raise ValueError("Unsupported comparison")
    programmes = {stable_id("cern", url) for url in approved["cern"].entry_urls}
    if keys != {
        (item, field) for item in programmes for field in ("eligibility", "registration_deadline")
    }:
        raise ValueError("Incomplete programme coverage")
    return expected, reference["reviewer"], reference["basis"]


def review(ledger, payload, now):
    expected, _, _ = references()
    ledger.migrate(payload)
    items = {o["id"]: o for o in payload["items"]}
    report = []
    for fact in expected:
        current = items.get(fact.item)
        issues = fact.issues(now)
        trusted, flags = ledger.resolve(fact.item, fact.field, valid=now, known=now)
        issues.update(flags)
        if trusted != fact:
            issues.add("unconfirmed_reference")
        if not current:
            issues.add("missing")
        else:
            evidence = current["verification"]["field_evidence"].get(fact.field, {})
            if evidence.get("conflict") or evidence.get("state") == "conflicted":
                issues.add("conflict")
            if evidence.get("state") != "observed":
                issues.add("incomplete")
            if evidence.get("source_url") != fact.url:
                issues.add("evidence_moved")
            quote = evidence.get("excerpt") or ""
            eligibility = fact.field == "eligibility"
            digest = (
                current["source"]["content_hash"]
                if eligibility
                else hashlib.sha256(quote.encode()).hexdigest()
            )
            if digest != fact.digest or quote != fact.excerpt:
                issues.add("evidence_changed")
            note = current["eligibility"]["note"] if eligibility else current.get(fact.field)
            if not note or not current["source"]["last_verified_at"]:
                issues.add("parser_regression")
            elif note != fact.value:
                changes = diff(fact, fact.model_copy(update={"value": note}), now)
                issues.update(changes)
        report.append({"item": fact.item, "field": fact.field, "issues": sorted(issues)})
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--import-reviewed", action="store_true")
    parser.add_argument("--data", type=Path, default=Path("docs/data/opportunities.json"))
    args = parser.parse_args()
    db = Ledger(args.ledger)
    try:
        if args.import_reviewed:
            facts, reviewer, basis = references()
            db.import_review(facts, reviewer=reviewer, basis=basis)
        report = review(db, json.loads(args.data.read_bytes()), datetime.now(UTC))
        count = db.db.execute(
            """SELECT count(*) FROM observations o WHERE NOT EXISTS
            (SELECT 1 FROM decisions d WHERE d.observation=o.id)"""
        ).fetchone()[0]
        print(json.dumps({"pending_observations": count, "comparisons": report}))
        return int(any(row["issues"] for row in report))
    finally:
        db.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
