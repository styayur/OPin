"""Run OCB v1 against immutable evidence, keeping simulated logic and real calls apart."""

import argparse
import json
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from crawler.cognition import decide, describe
from crawler.nexus import Record
from tools.nexus import consolidate, derive, from_row
from tools.ocb_cases import BASE, NOW, PINS, checked, corpus, labels


def ratio(n, d):
    return {"n": n, "d": d, "value": n / d if d else None, "low_support": d < 30}


def retrieval(tp, predicted, relevant):
    return {
        "precision": ratio(tp, predicted),
        "recall": ratio(tp, relevant),
        "f1": ratio(2 * tp, predicted + relevant),
    }


class Scores:
    """A wrong nonempty label is both a false positive and a missed gold value."""

    def __init__(self):
        self.counts = defaultdict(Counter)
        self.misses = []

    def field(self, case, name, observed):
        expected = case.fields[name]
        correct = (
            expected in observed
            if name == "type" and observed is not None
            else expected == observed
        )
        if not correct:
            self.misses.append({"key": case.key, "field": name, "locator": case.locator})
        for counter in [*self.groups(case), self.counts["field/" + name]]:
            counter["fields"] += 1
            counter["correct"] += int(correct)
            counter["predicted"] += int(observed not in (None, "", [], False))
            counter["relevant"] += int(expected not in (None, "", [], False))
            counter["tp"] += int(correct and bool(expected))

    def groups(self, case):
        for name in (
            "all",
            "source/" + case.source,
            "language/" + case.language,
            "kind/" + case.kind,
            "review/" + case.review,
        ):
            yield self.counts[name]
        if case.source == "ccfddl":
            yield self.counts["subject/" + case.fields["field"]]

    def notice(self, case, item, linked):
        for c in self.groups(case):
            c["samples"] += 1
            c["present"] += int(item is not None)
            c["linked"] += int(linked)
        if not linked:
            self.misses.append({"key": case.key, "field": "evidence", "locator": case.locator})
        values = read_fields(item) if item else {}
        for name in case.fields:
            self.field(case, name, values.get(name))

    def report(self):
        result = {}
        for name, c in sorted(self.counts.items()):
            result[name] = dict(
                samples=c.get("samples", c["fields"]),
                accuracy=ratio(c["correct"], c["fields"]),
                **retrieval(c["tp"], c["predicted"], c["relevant"]),
            )
            if c["samples"]:
                result[name]["evidence"] = ratio(c["linked"], c["samples"])
                result[name]["present"] = ratio(c["present"], c["samples"])
        return result


def read_fields(r):
    # Multi-label fields are only scored for the independently labelled facet.
    semantic = describe(r)
    dates = defaultdict(list)
    for event in semantic["dates"]:
        dates[event["event"]].append(event["value"])
    values = {name: getattr(r, name) for name in Record.model_fields}
    for name in ("project_start", "project_end", "published"):
        if dates[name]:
            values[name] = dates[name][0]
    values.update(
        type=semantic["types"],
        acronym=r.title.split(" " + r.edition + " · ")[0],
        rounds=dates["round"],
        deadline_day=r.deadline[:10],
        fee_free="free" in semantic["flags"],
        funding=", ".join(semantic["funding"]),
    )
    return values


def links(receipts):
    table = {}
    for key, receipt in receipts.items():
        for page in receipt["pages"]:
            for cell in page["rows"]:
                if key == "ccfddl":
                    label = cell["edition"]
                elif key == "simpler-grants":
                    label = "https://simpler.grants.gov" + cell["path"]
                elif key == "oist":
                    label = "oist-" + cell["line"].split()[0].lower() + "-2027"
                else:
                    label = cell.get("url")
                if label:
                    table[label] = (page, cell)
    return table


def evidence(case, row, links_by_key):
    if row is None or row.source != case.source:
        return False
    proof = row.evidence
    fields = proof.get("fields", {})
    if case.key in links_by_key:
        page, cell = links_by_key[case.key]
        return (
            proof.get("sha256") == page["sha256"]
            and proof.get("url") == page["url"]
            and row.observed == page["observed"]
            and fields == cell
            and (case.source != "ccfddl" or tuple(cell["deadlines"]) == case.rounds)
        )
    url = case.fields["url"]
    return row.url == url and fields.get("title", {}).get("source_url", "").rstrip("/") == url


def lookup(row):
    if row.source == "ccfddl":
        return row.evidence["fields"]["edition"]
    if row.source == "oist":
        return f"oist-{row.title.split()[2].lower()}-2027"
    if row.source in {"cie", "bjp-astro", "chinawriter", "cern"}:
        return row.id
    return row.url


def pairs(receipts):
    # The v0.9.0 CCFDDL page differs in its digest, timestamp and exactly three
    # missing editions. Recreate its bytes and verify the independent digest.
    page = receipts["ccfddl"]["pages"][0]
    old = {
        "observed": "2026-12-28T11:31:40.481794+00:00",
        "sha256": "61b586819625312ba0f56d556f1a75574f8eac8ffb4f9932ef4cffffbd87480a",
        "url": "https://ccfddl.com/conference/allconf.json",
        "rows": [
            r for r in page["rows"] if r["edition"] not in {"codesisss27", "cluster27", "emsoft27"}
        ],
    }
    frozen = json.dumps(old, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    if (
        sha256(frozen).hexdigest()
        != "1e352141da59521c778d1a429b845244ab2680049fcfb6722f7525c50f2db73b"
    ):
        raise ValueError("Cannot reproduce v0.9.0 page")
    rows = {r["edition"]: from_row("ccfddl", r, page, NOW) for r in page["rows"]}
    true = false = negatives = 0
    for raw in old["rows"]:
        a = from_row("ccfddl", raw, old, NOW)
        b = rows[raw["edition"]].model_copy(deep=True)
        true += int(len(consolidate([a, b])) == 1)
    series = defaultdict(list)
    for label in labels("conferences.csv"):
        series[label["file"]].append(label["edition"])
    for members in series.values():
        for a, b in combinations(members, 2):
            negatives += 1
            candidates = [rows[k].model_copy(deep=True) for k in (a, b)]
            false += int(len(consolidate(candidates)) == 1)
    return {
        "same_edition": len(old["rows"]),
        "distinct_editions": negatives,
        "false_merges": false,
        **retrieval(true, true + false, len(old["rows"])),
    }


def decisions(table):
    for i, group in enumerate(labels("decisions.json")):
        for target in group["targets"]:
            link = target
            if target.startswith("eu-"):
                link = "https://erasmus-plus.ec.europa.eu/projects/search/details/" + target[3:]
            row = table[link]
            at = datetime.fromisoformat(group["at"])
            for j, profile in enumerate(group["profiles"]):
                result = decide(row, describe(row), profile, at)
                proof = row.evidence.get("eligibility", "")
                required = [t for t in result["trace"] if t["role"] != "preference"]
                grounded = (
                    result["url"] == row.url
                    and datetime.fromisoformat(row.observed)
                    <= at
                    < datetime.fromisoformat(row.expires)
                    and row.status != "unavailable"
                    and not row.conflicts
                    and bool(required)
                    and all(
                        t["evidence"] and (t["evidence"] in proof or t["evidence"] == row.title)
                        for t in required
                    )
                )
                yield (
                    f"{target}/{i}/{j}",
                    row.source,
                    group["expected"],
                    result["overall"],
                    grounded,
                )


def synthetic():
    for vector in labels("synthetic.json"):
        row = Record(
            id="fixture",
            title="OCB fixture",
            source="fixture",
            kind="other",
            url="https://example.org/fixture",
            evidence={},
            observed="2026-12-29T00:00:00Z",
            expires="2026-12-30T00:00:00Z",
            conflicts=vector.get("conflicts", []),
        )
        at = datetime.fromisoformat(vector["at"]) if "at" in vector else NOW
        result = decide(row, vector["semantic"], vector["profile"], at)
        yield vector["id"], "synthetic", vector["expect"], result["overall"], True


def extraction():
    errors = []
    cases = labels("extraction.json")
    for case in cases:
        row = Record(
            id="fixture",
            title=case.get("title", "Fixture"),
            source="fixture",
            kind="other",
            location=case.get("location", ""),
            deadline=case.get("deadline", ""),
            url="https://example.org/fixture",
            evidence={"requirements": case.get("requirements", {})},
        )
        result = describe(row)
        facts = {f["field"]: f for f in result["facts"]}
        dates = {d["event"]: d["value"] for d in result["dates"]}
        for k, v in case.get("fields", {}).items():
            f = facts.get(k, {})
            if f.get("value") != v or f.get("locator") != "evidence.requirements." + k:
                errors.append([case["id"], k])
        for k, v in case.get("dates", {}).items():
            if dates.get(k) != v:
                errors.append([case["id"], k])
        for k in ("types", "disciplines", "flags"):
            if not set(case.get(k, [])).issubset(result[k]):
                errors.append([case["id"], k])
        if set(case.get("absent", [])).intersection(facts):
            errors.append([case["id"], "unsupported_fact"])
        if set(case.get("no_flags", [])).intersection(result["flags"]):
            errors.append([case["id"], "unsupported_flag"])
    passed = len(cases) - len({e[0] for e in errors})
    return dict(accuracy=ratio(passed, len(cases)), errors=errors)


def performance(cases, strata=None):
    outcomes = list(cases)
    counts = Counter((expected, actual) for _, _, expected, actual, _ in outcomes)
    errors = [
        dict(id=key, expected=expected, actual=actual)
        for key, _, expected, actual, _ in outcomes
        if expected != actual
    ]
    unsupported = [
        key
        for key, _, _, actual, grounded in outcomes
        if actual in {"met", "ineligible"} and not grounded
    ]
    total = len(outcomes)

    def measure(required, predicted):
        trials = [(a, b) for _, _, a, b, _ in outcomes if a in required]
        return ratio(sum(b in predicted for _, b in trials), len(trials))

    all_states = {"met", "ineligible", "partial", "unknown", "conflict"}
    uncertain = {"unknown", "partial"}
    decisive = {"met", "ineligible"}
    results = {
        "cases": total,
        "distinct_targets": len({key.split("/")[0] for key, *_ in outcomes}),
        "accuracy": ratio(total - len(errors), total),
        "determinate": measure(all_states, decisive),
        "determinate_on_known": measure(decisive, decisive),
        "false_admission": measure({"ineligible"}, {"met"}),
        "unsafe_admission": measure(all_states - {"met"}, {"met"}),
        "false_exclusion": measure({"met"}, {"ineligible"}),
        "unknown_retained": measure(uncertain, uncertain),
        "conflict_recognized": measure({"conflict"}, {"conflict"}),
        "matrix": {f"{a}/{b}": n for (a, b), n in sorted(counts.items())},
        "errors": errors,
        "unsupported": unsupported,
        **retrieval(
            counts["met", "met"],
            sum(b == "met" for _, _, _, b, _ in outcomes),
            sum(a == "met" for _, _, a, _, _ in outcomes),
        ),
    }
    if strata:
        for category in ("source", "kind", "language"):
            groups = defaultdict(list)
            for outcome in outcomes:
                groups[getattr(strata[outcome[1]], category)].append(outcome)
            results["by_" + category] = {k: performance(v) for k, v in sorted(groups.items())}
    return results


def run(baseline):
    for name, digest in PINS.items():
        checked(baseline / name, digest)
    receipts = json.loads((baseline / "api/v1/observations.json").read_bytes())
    cases = corpus(receipts)
    index = derive(baseline, deepcopy(receipts), NOW)
    sources = {c.source for c in cases}
    rows = [r for r in index.items if r.source in sources]
    table = {lookup(r): r for r in rows}
    if len(table) != len(rows):
        raise ValueError("Ambiguous record identity")
    retained = links(receipts)
    scores = Scores()
    for case in cases:
        row = table.get(case.key)
        scores.notice(case, row, evidence(case, row, retained))
    fields = scores.report()
    logic = performance(synthetic())
    projected = extraction()
    real = performance(decisions(table), {case.source: case for case in cases})
    dedup = pairs(receipts)
    checks = {
        "upstream_sample": fields["review/upstream_yaml"]["samples"] >= 300,
        "field_accuracy": all(
            fields[group]["accuracy"]["value"] >= 0.95
            for group in ("review/upstream_yaml", "review/agent_review", "all")
        ),
        "grounded": not real["unsupported"] and fields["all"]["evidence"]["value"] == 1,
        "false_admission": real["false_admission"]["value"] <= 0.01,
        "no_unsafe_pass": real["unsafe_admission"]["n"] == 0,
        "known_conditions": not real["errors"],
        "logical_boundaries": not logic["errors"],
        "semantic_boundaries": not projected["errors"],
        "edition_integrity": dedup["f1"]["value"] == 1,
    }
    return dict(
        name="OCB v1",
        baseline=BASE,
        inputs=PINS,
        evaluated_at=NOW.isoformat(),
        real=dict(fields=fields, field_errors=scores.misses, decisions=real, deduplication=dedup),
        synthetic=logic,
        synthetic_extraction=projected,
        checks={k: "PASS" if passed else "FAIL" for k, passed in checks.items()},
        status="PASS" if all(checks.values()) else "FAIL",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True, help="docs from OPin v0.9.1")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    report = run(args.baseline)
    data = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(data + "\n", encoding="utf8", newline="\n")
        print(report["checks"])
    else:
        print(data)
    if args.gate and report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
