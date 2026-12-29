"""Frozen source labels and a second, independent interpretation of retained cells.

No application or extraction imports here. Receipt comparisons begin *after*
HTTP and HTML projection. They do not measure whether the publisher listed
additional records. Check the stronger upstream and agent strata separately.
"""

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmarks/ocb/v1"
BASE = "583e680074a6bcb81015f479228062a3ff383bb6"
NOW = datetime.fromisoformat("2026-12-29T13:00:00Z")
PINS = {
    "api/v1/observations.json": "e9df1e5d3504c91618cf5f0eed4325bb5081400ac1bdf16be1d7c1e9d9ed1aeb",
    "data/opportunities.json": "c61d7fcfec672bcbd1bff35fa0931a98b1f0dd047d4d4e6bd19e228a10f5d852",
    "data/status.json": "c9bae65bfc1be0f3fbe93ac82a8321be3c4fe37c46d9bd4f9054c496a3d9ee4d",
}
LABELS = {
    "conferences.csv": "e81cce780c7d7fa18a0a29a7c6e13ac7c12d96f774e95cece250b18ae1684564",
    "decisions.json": "0765b3db0bd50af48eba9f9f300c01bfa5f18a04bf6070bef2e99a02d005bb28",
    "synthetic.json": "1da45ad8257515afcce9204838a5b9e74178c2bdb755b5806fe5fa43c847d7d6",
    "extraction.json": "c50364c96a69a46ada08898bf0ee24dcee4e674d93a675e7c63214b3f95426bd",
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def checked(path, digest):
    raw = path.read_bytes()
    if path.suffix == ".csv":
        raw = raw.replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != digest:
        raise ValueError("Unexpected OCB input digest for " + path.name)
    return raw.decode("utf8")


def labels(name):
    text = checked(DATA / name, LABELS[name])
    return list(csv.DictReader(text.splitlines())) if name.endswith(".csv") else json.loads(text)


@dataclass(frozen=True)
class Case:
    key: str
    source: str
    kind: str
    review: str
    fields: dict
    language: str = "en"
    locator: str = ""
    rounds: tuple = ()


def civil(day, month, year):
    return date(int(year), MONTHS.index(month[:3]) + 1, int(day)).isoformat()


def us_date(value):
    month, day, year = value.replace(",", "").split()
    return civil(day, month, year)


def british(value):
    if value in {"N/A", "To be confirmed", "Open - no closing date"}:
        return ""
    day, month, year, *time = value.split()
    result = civil(day, month, year)
    if not time:
        return result
    clock, zone, unit = time
    if (zone, unit) != ("UK", "time"):
        raise ValueError("Unexpected zone")
    hour, minute = clock[:-2].split(":")
    hour = int(hour) % 12 + (12 if clock.endswith("pm") else 0)
    instant = datetime.fromisoformat(f"{result}T{hour:02d}:{minute}")
    return instant.replace(tzinfo=ZoneInfo("Europe/London")).isoformat()


def conferences():
    for r in labels("conferences.csv"):
        rounds = r["rounds"].split("|")
        fields = dict(
            edition=r["year"],
            field=r["subject"],
            acronym=r["acronym"],
            location=r["place"].strip(),
            type="conference",
            deadline=r["deadline"],
            rounds=[s.split()[0] for s in rounds if s != "TBD"],
        )
        yield Case(
            r["edition"],
            "ccfddl",
            "conference",
            "upstream_yaml",
            fields,
            locator=r["file"],
            rounds=tuple(rounds),
        )


def official(receipts):
    for key in (
        "ukri",
        "simpler-grants",
        "erasmus-mundus",
        "board-rocketlab",
        "lever-SimbeRobotics",
    ):
        for page in receipts[key]["pages"]:
            for raw in page["rows"]:
                fields = {"title": raw["title"].strip()}
                if key == "ukri":
                    f = raw["fields"]
                    link = raw["url"]
                    kind = "research funding"
                    fields.update(
                        opens=british(f["Opening date"]),
                        deadline=british(f["Closing date"]),
                        status=f["Opportunity status"].lower(),
                        organizer=f["Funders"],
                        program=f["Funding type"],
                    )
                    if f["Funding type"] != "Other":
                        fields["funding"] = f["Funding type"]
                elif key == "simpler-grants":
                    link = "https://simpler.grants.gov" + raw["path"]
                    kind = "grant"
                    fields.update(
                        type="grant",
                        program=raw["number"],
                        organizer=raw["agency"],
                        deadline=us_date(raw["closing"]),
                        published=us_date(raw["posted"]),
                        status=raw["status"].lower(),
                    )
                elif key == "erasmus-mundus":
                    link = raw["url"]
                    kind = "exchange"
                    fields.update(type="exchange", deadline="")
                else:
                    link = raw["url"]
                    kind = "internship"
                    fields.update(type="internship", location=raw["place"])
                yield Case(link, key, kind, "receipt_cells", fields)
    for season, due, start, end in [
        ("Spring", "2026-10-15T23:59:00+09:00", "2027-04-01", "2027-09-30"),
        ("Fall", "2027-04-15T23:59:00+09:00", "2027-10-01", "2028-03-31"),
    ]:
        yield Case(
            f"oist-{season.lower()}-2027",
            "oist",
            "research internship",
            "agent_review",
            dict(
                type="research_internship",
                deadline=due,
                project_start=start,
                project_end=end,
                url="https://www.oist.jp/admissions/research-internship/apply-research-internship",
            ),
            locator=f"Selection Schedule / {season} 2027",
        )


# Separately read retained pages. An unrestricted commercial right granted to
# the organizer, or a winner's expenses, tells us nothing about entry fees.
ENTRY = {
    "40726903": True,
    "40821768": True,
    "40776857": True,
    "40835261": True,
    "40708202": True,
    "40698949": True,
    "40804437": False,
    "40783999": False,
}


def legacy():
    path = ROOT / "tests/blind.csv"
    text = checked(path, "65287a9b8892724db8ebb94ee0210b72fb63d636aad280ad9913af4a21646303")
    for r in csv.DictReader(text.splitlines()):
        if r["source_id"] not in {"chinawriter", "cie", "bjp-astro"} or r["publishable"] != "1":
            continue
        kind = {"chinawriter": "literature", "cie": "academic", "bjp-astro": "photography"}
        url = r["canonical_url"]
        fields = {"url": url}
        if r["cutoff_kind"] in {"submission", "nomination", "application", "quarterly_review"}:
            fields["deadline_day"] = r["cutoff_date"]
        elif r["cutoff_kind"] in {"event_end", "submission_month"}:
            fields["deadline_day"] = ""
        code = url.split("-")[-1].removesuffix(".html")
        if code in ENTRY:
            fields["fee_free"] = ENTRY[code]
        source = r["source_id"]
        yield Case(r["id"], source, kind[source], "legacy_recheck", fields, "zh", r["cutoff_kind"])
    path = ROOT / "sources/veritas.json"
    veritas = checked(path, "1c181229417df6e432b10c1fe1f79729783b9e0d579e5eb19da9aa1f854b95f8")
    for r in json.loads(veritas)["facts"]:
        if r["field"] == "registration_deadline":
            yield Case(
                r["item"],
                "cern",
                "internship",
                "agent_review",
                dict(url=r["url"].rstrip("/"), deadline=r["value"]),
                locator=r["locator"],
            )


def corpus(receipts):
    cases = [*conferences(), *official(receipts), *legacy()]
    if len(cases) != 1878 or len({c.key for c in cases}) != len(cases):
        raise ValueError("Incomplete or duplicate OCB sample")
    return cases
