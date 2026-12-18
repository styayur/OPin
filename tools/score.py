"""Score the dated regression set against an OPin JSON snapshot."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path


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
            check("status", bool(item) and sample["status"] == item["status"])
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


if __name__ == "__main__":
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/data/opportunities.json")
    print(score(json.loads(path.read_text(encoding="utf-8"))))
