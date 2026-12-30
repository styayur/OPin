"""Compare a frozen index, extension and health report at one declared instant.

No network. Never re-label old text with the latest extractors.
"""

import argparse
import json
from collections import Counter, defaultdict
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from crawler.actionability import grouped
from crawler.cognition import current_facets
from crawler.config import SOURCES_DIR
from crawler.eligibility import decide
from crawler.nexus import Index, fold, moment

SCENARIOS = SOURCES_DIR.parent / "benchmarks/scenarios-v0100.json"
FIELDS = [
    "verified_open",
    "stated_eligibility",
    "requirements",
    "explicit_individual",
    "undergraduate_path",
    "international_path",
    "funding_evidence",
    "cost",
    "materials",
    "apply",
    "complete_conditions",
]


def priority(row, c, sem, at):
    if c["layer"] == "archive":
        return 7
    if c["verified_open"] and not c["requirements"]:
        return 1
    if c["layer"] == "radar" and c["explicit_individual"]:
        return 2
    if sem["funding"] or "grant" in sem["types"]:
        return 3
    if c["undergraduate_path"] or {"research_internship", "exchange"} & set(sem["types"]):
        return 4
    if (
        row.deadline
        and at.date() <= moment(row.deadline).date() <= (at + timedelta(days=45)).date()
    ):
        return 5
    return 6 if "engineering" in sem["flags"] or "marine" in sem["disciplines"] else 8


def scenarios(index, sem, items, at):
    out = {}
    for name, frozen in json.loads(SCENARIOS.read_bytes()).items():
        f = frozen["filters"]
        profile = frozen["synthetic_profile"]
        flags = {k if v is True else v for k, v in f.items() if k not in ("type", "discipline")}
        retained, strict, missing, rejected = {}, {}, Counter(), Counter()
        matched = 0
        for row in index.items:
            c, s = items[row.id], sem[row.id]
            if c["layer"] == "archive":
                continue
            unknown = set()
            if f["type"] not in s["types"]:
                if s["types"] != ["other"]:
                    rejected["different_type"] += 1
                    continue
                unknown.add("type")
            discipline = f.get("discipline")
            if (
                discipline
                and discipline not in s["disciplines"]
                and not (discipline == "engineering" and "engineering" in s["flags"])
            ):
                if s["disciplines"]:
                    rejected["different_discipline"] += 1
                    continue
                unknown.add("discipline")
            confirmed, denied = current_facets(row, s, at)
            if flags & denied:
                rejected["explicit_exclusion"] += 1
                continue
            matched += 1
            unknown.update(flags - confirmed)
            if not c["fresh"]:
                unknown.add("current")
            missing.update(unknown)
            result = decide(row, s, profile, at)
            retained[row.id] = result["overall"]
            if not unknown:
                strict[row.id] = dict(
                    layer=c["layer"],
                    source=row.source,
                    deadline=row.deadline,
                    decision=result["overall"],
                    review=result["review"],
                    url=row.url,
                    failed_leaves=[r["locator"] for r in result["trace"] if r["state"] == "FALSE"],
                )
        out[name] = dict(
            frozen=frozen,
            active=matched + sum(rejected.values()),
            retained=matched,
            retained_decisions=Counter(retained.values()),
            strict=len(strict),
            strict_open=sum(v["layer"] == "verified" for v in strict.values()),
            strict_met=sum(v["decision"] == "met" for v in strict.values()),
            strict_not_rejected=sum(v["decision"] != "ineligible" for v in strict.values()),
            missing=missing,
            rejected_first_reason=rejected,
            retained_by_id=retained,
            strict_by_id=strict,
        )
    return out


def structure(index, items):
    """Account for shared platforms separately. Unidentified publishers do not get new IDs."""
    axes = defaultdict(lambda: defaultdict(Counter))
    for row in index.items:
        c = items[row.id]
        labels = [
            ("publisher", fold(row.organizer) if row.organizer else None),
            ("official_link_host", urlsplit(row.url).hostname if row.official else None),
            ("listing_host", urlsplit(index.sources[row.source]["url"]).hostname),
            (
                "mechanism",
                "public_job_board_json"
                if row.source.startswith(("board-", "lever-"))
                else "community_json"
                if row.source == "ccfddl"
                else "legacy"
                if index.sources[row.source].get("origin") == "horizon"
                else "public_search"
                if row.source in {"simpler-grants", "ukri", "erasmus-mundus"}
                else "official_notice",
            ),
        ]
        if row.source.startswith(("board-", "lever-")):
            labels.append(
                ("shared_job_platform", row.source.split("-")[0].replace("board", "greenhouse"))
            )
        if row.source in {"simpler-grants", "ukri", "ccfddl", "erasmus-mundus"}:
            labels.append(("shared_catalogue", row.source))
        for group, include in (
            ("all", True),
            ("active", c["layer"] != "archive"),
            ("verified", c["verified_open"]),
            ("actionable", c["actionable"]),
        ):
            if include:
                for key, label in labels:
                    axes[group][key][label or "unspecified"] += 1
    for dimensions in axes.values():
        for name, counter in list(dimensions.items()):
            unresolved = counter.pop("unspecified", 0)
            total = counter.total()
            dimensions[name] = dict(
                known=total,
                unknown=unresolved,
                distinct=len(counter),
                hhi=sum(v * v for v in counter.values()) / (total * total) if total else None,
                counts=counter,
                **{
                    f"top{k}": sum(v for _, v in counter.most_common(k)) / total if total else None
                    for k in (1, 4, 10)
                },
            )
    return axes


def snapshot(folder, when=None):
    raw = (folder / "index.json").read_bytes()
    ext = (folder / "semantics.json").read_bytes()
    index = Index.model_validate_json(raw)
    sem = json.loads(ext)
    at = moment(when or index.generated)
    result = grouped(index, sem, at, details=True)
    result.update(index_sha256=sha256(raw).hexdigest(), semantics_sha256=sha256(ext).hexdigest())
    data = result["items"]
    result["structure"] = structure(index, data)
    result["scenarios"] = scenarios(index, sem["items"], data, at)
    result["health"] = Counter(source["health"]["state"] for source in index.sources.values())
    result["layers"] = Counter(c["layer"] for c in data.values())
    fields = defaultdict(Counter)
    for row in index.items:
        c = data[row.id]
        s = sem["items"][row.id]
        c["missing"] = [key for key in FIELDS if not c[key]]
        c["priority"] = priority(row, c, s, at)
        c["source"] = row.source
        fields[row.source].update({k: int(c[k]) for k in [*FIELDS, "actionable", "fresh"]})
        fields[row.source]["n"] += 1
    result["sources"] = {
        key: dict(run=s.get("run"), fields=fields[key], **s["health"])
        for key, s in index.sources.items()
    }
    return result


def matrix(old, new):
    pending = json.loads((SOURCES_DIR / "unpublished.json").read_bytes())["attempts"]
    result = {}
    for key in sorted(old["sources"].keys() | new["sources"].keys()):
        start = old["sources"].get(key, {})
        end = new["sources"].get(key, {})
        missing = pending.get(key)
        retried = bool(
            end.get("last_attempt")
            and (
                not start.get("last_attempt")
                or moment(end["last_attempt"]) > moment(start["last_attempt"])
            )
        )
        result[key] = dict(
            before=start,
            after=end,
            checkpoint=missing,
            attempted_since_baseline=retried,
            recovered=retried and end["state"] in {"HEALTHY", "EMPTY_VALID"},
            next_action=end.get("action"),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", type=Path, default=Path("docs/api/v1"))
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--at", help="ISO 8601 time with offset, defaults to generation time")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = snapshot(args.api, args.at)
    if args.baseline:
        old = snapshot(args.baseline)
        report["baseline"] = old["index_sha256"]
        report["source_changes"] = matrix(old, report)
        report["missing_historical_ids"] = sorted(old["items"].keys() - report["items"].keys())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(report["as_of"], report["layers"], report["totals"]["actionable"]["n"])
    print({k: (v["retained"], v["strict"]) for k, v in report["scenarios"].items()})


if __name__ == "__main__":
    main()
