"""Score the dated regression set against an OPin JSON snapshot."""

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo


def score(payload):
    items = {o["id"]: o for o in payload["items"]}
    hits = Counter()
    totals = Counter()
    misses = []

    def check(key, matched):
        totals[key] += 1
        hits[key] += int(matched)
        if not matched:
            misses.append((sample["id"], key))

    with Path("tests/discovery.csv").open(encoding="utf-8") as stream:
        for sample in csv.DictReader(stream):
            uid = sample["id"]
            item = items.get(uid)
            include = sample["status"] != "exclude"
            check("inclusion", bool(item) == include)
            if not include:
                continue
            check(
                "status", bool(item) and expected(sample["status"], item, payload) == item["status"]
            )
            check("category", bool(item) and sample["category"] == item["categories"][0])
            if sample["organizers"]:
                check(
                    "organizer",
                    bool(item)
                    and sample["organizers"].split("|") == [p["name"] for p in item["organizers"]],
                )
            if sample["cutoff"]:
                key = sample["kind"] + "_deadline"
                cutoff = payload.get("coarse_dates", {}).get(uid, {}).get(key) or (item or {}).get(
                    key
                )
                precision = "month" if len(sample["cutoff"]) == 7 else "date"
                check(
                    "deadline",
                    bool(item)
                    and sample["cutoff"] == cutoff
                    and item["date_precision"].get(key) == precision,
                )
    return dict(hits), dict(totals), misses


def expected(status, item, payload):
    if status == "unknown":
        # A reviewed month or year has no public placeholder day. It can only
        # move from unknown to closed after the entire local period has ended.
        coarse = payload.get("coarse_dates", {}).get(item["id"], {})
        for field in ("registration_deadline", "submission_deadline"):
            if item.get(field):
                break
            if field not in coarse:
                continue
            precision = item["date_precision"].get(field)
            pattern = {"month": "%Y-%m", "year": "%Y"}.get(precision)
            period = coarse[field]
            if not pattern or datetime.strptime(period, pattern).strftime(pattern) != period:
                raise ValueError("Invalid coarse deadline")
            now = datetime.fromisoformat(payload["generated_at"])
            local = now.astimezone(ZoneInfo(item["timezone"] or "UTC"))
            return "closed" if period < local.strftime(pattern) else "unknown"
    if status not in {"open", "upcoming"}:
        return status
    now = datetime.fromisoformat(payload["generated_at"])

    def passed(raw, closing):
        if "T" in raw:
            return datetime.fromisoformat(raw) <= now
        today = now.astimezone(ZoneInfo(item["timezone"] or "UTC")).date().isoformat()
        return raw < today if closing else raw <= today

    end = item.get("registration_deadline") or item.get("submission_deadline")
    if end and passed(end, True):
        return "closed"
    start = item.get("registration_opens_at")
    return "upcoming" if start and not passed(start, False) else "open"


def _bind_listing(core, target, origin, excerpt, cells, stamp):
    fields = [core, target, origin, excerpt, cells, stamp]
    return sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def proof_digest(o):
    from crawler.availability import LISTING_FIELDS

    evidence = {
        k: [v["source_url"], v.get("excerpt")]
        for k, v in o["verification"]["field_evidence"].items()
        if k
        in {
            "title",
            "registration_deadline",
            "registration_opens_at",
            "submission_deadline",
            "organizers",
            "eligibility",
            "status",
            "event_end",
        }
    }
    fields = [evidence, o["date_precision"], o["event_end"]]
    if o["source"]["source_id"] == "cern":
        fields.append(o["source"]["content_hash"])
    core = sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
    proofs = o["verification"]["field_evidence"]
    listing = proofs.get("listing_status")
    if not listing:
        return core
    # New observations are bound to the original cells. An older flat excerpt
    # is usable only at the instant in the retained source receipt.
    structured = any(k in proofs for k in LISTING_FIELDS)
    return _bind_listing(
        core,
        o["source"]["canonical_url"],
        listing["source_url"],
        listing.get("excerpt"),
        [proofs.get(k, {}).get("excerpt") for k in LISTING_FIELDS] if structured else None,
        None if structured else listing["observed_at"].replace("Z", "+00:00"),
    )


def reviewed_proof(row, item):
    from crawler.availability import LISTING_FIELDS, reviewed_cells, reviewed_listing

    # The old reviewed CSV is immutable. Extend its expected digest with
    # independently retained source material, never with the candidate text.
    if not row["id"].startswith("esa-"):
        return row["proof"]
    cells = reviewed_cells(row["url"])
    if not cells:
        return row["proof"]
    receipt = reviewed_listing()
    structured = any(k in item["verification"]["field_evidence"] for k in LISTING_FIELDS)
    return _bind_listing(
        row["proof"],
        row["url"],
        receipt["source_url"],
        " ".join(cells),
        [cells[0], cells[3], cells[4]] if structured else None,
        None if structured else receipt["observed_at"],
    )


def regressions(payload):
    from urllib.parse import urlsplit

    from crawler.availability import availability, instant, listing_declaration
    from crawler.models.opportunity import Opportunity
    from crawler.record import stable_id
    from crawler.security.urls import normalize_url
    from crawler.sources import load_registry

    sources = {s.id: s for s in load_registry().enabled_sources()}
    items = {o["id"]: o for o in payload["items"]}
    if len(items) != len(payload["items"]) or not items:
        yield "duplicate or empty records"
    reviewed = set()
    with Path("tests/reviewed.csv").open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            uid = row["id"]
            if uid in reviewed:
                yield uid + " duplicate review"
            reviewed.add(uid)
            o = items.get(uid)
            if not o:
                yield uid + " removed"
                continue
            actual = dict(
                o,
                proof=proof_digest(o),
                categories="|".join(o["categories"]),
                organizers="|".join(x["name"] for x in o["organizers"]),
                eligibility=o["eligibility"]["note"],
                url=o["source"]["canonical_url"],
            )
            row["status"] = expected(row["status"], o, payload)
            for key, value in row.items():
                if key == "proof":
                    value = reviewed_proof(row, o)
                if value != (actual[key] or ""):
                    yield f"{uid} review change in {key}"
    for uid in sorted(items.keys() - reviewed):
        yield uid + " missing field review"
    with Path("tests/blind.csv").open(encoding="utf8") as stream:
        for label in csv.DictReader(stream):
            if label["opportunity"] == "no" and label["id"] in items:
                yield label["id"] + " non-opportunity"
    total_open = 0
    now = instant(payload["generated_at"])
    for uid, o in items.items():
        try:
            record = Opportunity.model_validate(o)
        except ValueError:
            yield uid + " invalid schema"
            continue
        info = availability(record, now)
        if info != payload["quality"][uid].get("availability"):
            yield uid + " availability mismatch"
        total_open += info["verified_open"]
        source = record.source
        spec = sources.get(source.source_id)
        urls = [source.canonical_url] + [
            p.source_url for p in record.verification.field_evidence.values()
        ]
        if (
            not spec
            or stable_id(source.source_id, source.canonical_url) != uid
            or any(urlsplit(u).hostname not in spec.allowed_hosts for u in urls)
        ):
            yield uid + " unapproved origin"
        if spec and spec.adapter == "programme":
            # A shared host is not proof that a field came from this application.
            # ESA lists several applications on a single reviewed timetable.
            origins = {p.source_url for p in record.verification.field_evidence.values()}
            if (
                len(origins) != 1
                or not origins.issubset(spec.entry_urls)
                or (spec.id != "esa" and normalize_url(next(iter(origins))) != source.canonical_url)
            ):
                yield uid + " mismatched programme evidence"
        v = o["verification"]
        if any(k.startswith("listing_") for k in v["field_evidence"]) and not listing_declaration(
            record
        ):
            yield uid + " status cell does not match the application"
        verified = v["reviewed_at"]
        if (
            verified != o["source"]["last_verified_at"]
            or verified != payload["quality"][uid]["last_verified"]
        ):
            yield uid + " verification mismatch"
        if o["status"] in ("open", "rolling", "upcoming") and not verified:
            yield uid + " unverified"
        if o["status"] in {"archived", "cancelled"} and (
            not verified or not v["field_evidence"].get("status", {}).get("excerpt")
        ):
            yield uid + " missing withdrawal or cancellation evidence"
        for field in (
            "title",
            "registration_opens_at",
            "registration_deadline",
            "submission_deadline",
            "organizers",
        ):
            if o[field] and not v["field_evidence"].get(field, {}).get("excerpt"):
                yield uid + " missing evidence " + field
        if o["eligibility"]["note"] and not v["field_evidence"].get("eligibility", {}).get(
            "excerpt"
        ):
            yield uid + " missing eligibility evidence"
    if total_open != payload["counts"].get("verified_open"):
        yield "unsupported verified opening count"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path, default=Path("docs/data/opportunities.json"))
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    payload = json.loads(args.path.read_text(encoding="utf-8"))
    hits, totals, misses = score(payload)
    issues = list(regressions(payload))
    print(
        json.dumps(dict(hits=hits, totals=totals, misses=misses, review=issues), ensure_ascii=False)
    )
    return int(args.gate and bool(misses or issues))


if __name__ == "__main__":
    raise SystemExit(main())
