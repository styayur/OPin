"""Frozen inputs for OCB v2. No network, inference or label-generation path."""

import csv
import io
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from lxml import etree

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/ocb/v2"
SUPPLEMENT = {
    "sydney-input.json": "3a3114a8a935be99e66e90e6f5000d4c94e7d97c77a149c11237dd02fe2dffb8",
    "sydney.json": "d4553ab3c970fc1ce1190f1c1fe8e16b8bd8f513e8571058e70acebe02338d19",
}
PINS = {
    "adverse.json": "9338fe81b900a8306800f9d5f4b256fb2a93f2f6452c99fe08f72cac25148ca0",
    "projection.json": "ba740688039d0c86f1ab2af31611df2b481aace0704d85c9c4b78cb67bd79390",
    "answers.json": "4418ffd117ac51757d968f694f7649c09844013dd91d6a22bf713daa7dab4755",
    "audit.json": "1b114e61a71dfa9e3613addff98734716d4ed702a74237b92c3c9e53d23a1a00",
    "calls.json": "a4e1388a341e7ecdd72397949ca33392a0e8d41360cf420533b633160802470f",
    "pairs.csv": "7e0b0bdadcd0fc3779ac5a11129cdc1deb13f0be1e9314eafdf9443d475ac1da",
    "profiles.csv": "6328facf812cf28417781f39ee320416a779a3a20dd00d005bd2ceaad450727f",
    "receipts.json": "8ac0a4b2c2b7147d10a115ddbe4a7948f656972586f14f33632b16df4018e721",
    "vacancies.csv": "aec88edf60dbf776fa0a33d440f07451d18a3ec6c2c6f98385861efcdb70e77c",
}


def read(name, root=ROOT):
    data = (root / name).read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != (PINS | SUPPLEMENT)[name]:
        raise ValueError(f"OCB v2 input digest mismatch: {name}")
    if name.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(data.decode("utf8"))))
    return json.loads(data)


def validate_groups(vacancies, profiles, pairs):
    identifiers = {v["hire"] for v in vacancies}
    employers = {v["employer"] for v in vacancies}
    if len(vacancies) != len(identifiers) or len(employers) != len(identifiers):
        raise ValueError("Repeated employer or notice")
    if employers & {pair["employer"] for pair in pairs}:
        raise ValueError("Deduplication and decision sets overlap")
    splits = defaultdict(set)
    for case in profiles:
        splits[case["hire"]].add(case["split"])
    if identifiers != splits.keys() or any(len(v) != 1 for v in splits.values()):
        raise ValueError("Unmatched ID or split leakage")
    for v in vacancies:
        if "hard" not in splits[v["hire"]] and (
            ("time_out" in splits[v["hire"]]) != (v["updated"] >= "20261226")
        ):
            raise ValueError("Date split leakage")


def validate_calls(calls):
    sources = defaultdict(set)
    for item in calls:
        for ref in item["receipts"]:
            sources[urlsplit(ref["url"]).hostname].add(item["split"])
    if any(len(parts) != 1 for parts in sources.values()):
        raise ValueError("Programme source split leakage")
    if len({item["key"] for item in calls}) != len(calls):
        raise ValueError("Repeated programme")


def vacancy_url(v):
    return (
        "https://job.taiwanjobs.gov.tw/Internet/jobwanted/JobDetail.aspx"
        f"?EMPLOYER_ID={v['employer']}&HIRE_ID={v['hire']}"
    )


def verified_bytes(path, digest):
    if path.stat().st_size > 12_000_000:
        raise ValueError("Oversize private evidence")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Private receipt digest mismatch")
    return raw


def verify_xml(directory):
    """Optionally compare the public cells to private, byte-identical source XML."""
    references = defaultdict(list)
    for row in read("pairs.csv") + read("vacancies.csv"):
        references[row["feed"]].append(row)
    for feed, receipt in read("receipts.json").items():
        raw = verified_bytes(directory / (feed + ".xml"), receipt["sha256"])
        doc = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
        if doc.tag != "DataList" or len(doc) != receipt["rows"]:
            raise ValueError("Wrong XML scope")
        for row in references[feed]:
            cell = doc[int(row["line"]) - 1]
            fields = {c.tag.partition("\uff08")[0]: c.text or "" for c in cell}
            digest = sha256(etree.tostring(cell, method="c14n")).hexdigest()
            if digest != row["row_hash"] or fields["URL_QUERY"] != vacancy_url(row):
                raise ValueError("Wrong XML row")
            if "education" in row and (
                fields["EDGRDESC"] != row["education"]
                or fields["EXPERIENCE"] != row["experience"]
                or fields["CJOB2_COUNT"] != row["occupation"]
                or fields["STOP_DATE"] != row["stop"]
                or fields["TRANDATE"] != row["updated"]
                or row["detail"] not in fields["JOB_DETAIL"]
            ):
                raise ValueError("XML cell mismatch")
    return sum(map(len, references.values()))


def project_private(directory):
    """Optional source replay. Re-extract only predictions, never change an answer."""
    from crawler import details, summer
    from tools.intake import project

    references = read("audit.json")
    selected = {item["url"] for item in references}
    sources = {"ukri": "ukri", "kaust": details.KAUST, "whoi": summer.WHOI, "hku": summer.HKU}
    documents = {}
    for case in references + read("calls.json"):
        for ref in case["receipts"]:
            url = ref["url"]
            if url not in documents:
                path = directory / urlsplit(url).hostname / ref["sha256"]
                documents[url] = verified_bytes(path, ref["sha256"])
    result = defaultdict(list)
    seen = set()
    for case in references:
        group = case["cluster"]
        # Programme guide + complete catalogue were collected independently of
        # three detail-page checks. WHOI's fourth page is a separate cross-check.
        limit = {"kaust": 2, "whoi": 3}.get(group, 1)
        for ref in case["receipts"][:limit]:
            url = ref["url"]
            if url in seen:
                continue
            seen.add(url)
            rows = project(sources[group], documents[url].decode("utf8"))
            result[group].append(
                {**ref, "rows": [r for r in rows if "url" not in r or r["url"] in selected]}
            )
    return result


def verify_scholarships(directory):
    from crawler import sydney

    pages = []
    for ref in read("sydney.json"):
        digest = ref["sha256"]
        raw = verified_bytes(directory / digest, digest)
        pages.append(
            {
                "observed": ref["observed"],
                "url": ref["url"],
                "sha256": digest,
                "rows": sydney.project(raw.decode("utf8")),
            }
        )
    if pages != read("sydney-input.json"):
        raise ValueError("Sydney scholarship replay mismatch")
