"""Offline source review. Never writes to intake, release snapshots or source clocks."""

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from unicodedata import normalize

from bs4 import BeautifulSoup

MATRIX = Path(__file__).resolve().parents[1] / "sources/research-empiria.json"

# These are literal subject searches over the announcement, never over the
# publisher name or the site menu. No evidence or eligibility is inferred.
SUBJECTS = {
    "Marine Engineering": r"marine engineering|轮机工程|船舶动力工程",
    "Naval Architecture": r"naval architecture|船舶与海洋工程|船舶工程|造船工程",
    "Ocean Engineering": r"ocean(?:ographic)? engineering|海洋工程",
    "Marine Propulsion": r"(?:marine|ship) propulsion|船舶推进|船舶动力",
    "Maritime Technology": r"maritime technology|海事技术|航海技术",
    "Ship Design": r"ship design|船舶设计",
    "Offshore Engineering": r"offshore engineering|海上工程|近海工程",
    "Maritime Decarbonisation": r"maritime decarboni[sz]ation|海事脱碳|航运脱碳",
    "Sustainable Shipping": r"sustainable shipping|可持续航运|绿色航运",
    "Marine Robotics": r"marine robotics|水下机器人|海洋机器人",
    "Marine Energy": r"marine energy|海洋能",
    "Ship Machinery": r"ship machinery|船舶机械|船用机械",
    "Thermal Engineering": r"thermal engineering|热能工程|热力工程",
}


def search(index):
    groups = {term: [] for term in SUBJECTS}
    found = {}
    patterns = {
        name: re.compile(r"(?<![a-z])(?:" + query + r")(?![a-z])")
        for name, query in SUBJECTS.items()
    }
    seen = set()
    for row in index["items"]:
        uid = row["id"]
        if uid in seen:
            raise ValueError("Duplicate v1 ID")
        seen.add(uid)
        for field in ("title", "field", "program"):
            text = normalize("NFKC", row.get(field, "")).lower()
            text = re.sub(r"[\s_\u2010-\u2014-]+", " ", text)
            for subject, pattern in patterns.items():
                if pattern.search(text) and uid not in groups[subject]:
                    groups[subject].append(uid)
                    found[uid] = row["layer"]
    return dict(
        as_of=index["generated"],
        denominator=len(seen),
        matches=len(found),
        layers=dict(sorted(Counter(found.values()).items())),
        subjects={k: sorted(v) for k, v in groups.items()},
    )


def _words(element):
    return " ".join(" ".join(element.stripped_strings).split())


def _single(matches):
    if len(matches) != 1:
        raise ValueError("Ambiguous grant detail")
    return matches[0]


def grant_fields(record, body):
    """Confirm exact identity on the public HTML. Do not store free-form eligibility text."""
    if record["source"] != "simpler-grants" or not re.fullmatch(
        r"https://simpler\.grants\.gov/opportunity/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
        record["url"],
    ):
        raise ValueError("Unexpected source")
    page = _single(BeautifulSoup(body, "lxml").select("main"))

    def block(label):
        return _words(_single(page.find_all(string=label)).parent.parent)

    program = block("Funding opportunity number").split(":")[-1].strip()
    issuer = _words(_single(page.find_all(string="Agency:")).parent).removeprefix("Agency: ")
    closing = block("Closing").split(":")[-1].strip()
    deadline = datetime.strptime(closing, "%B %d, %Y").date().isoformat()
    if (
        record["program"] != program
        or record["organizer"] != issuer
        or record["title"] != _words(_single(page.select("h1")))
        or record["deadline"] != deadline
    ):
        raise ValueError("Grant identities or deadlines differ")
    route = _single(
        [a["href"] for a in page.select("a[href]") if _words(a) == "Apply on Grants.gov"]
    )
    if not re.fullmatch(r"https://www\.grants\.gov/search-results-detail/[0-9]+", route):
        raise ValueError("Unverified application referral")
    status = _words(_single(page.select('[data-testid="opportunity-header-status"]')))
    if status != "Open Open opportunity":
        raise ValueError("Review changed grant status")

    def award(label):
        value = block(label).removeprefix(label + " ")
        if value == "Not specified":
            return None
        if not re.fullmatch(r"\$[0-9]{1,3}(?:,[0-9]{3})*", value):
            raise ValueError("Unrecognised USD award amount")
        return int(value[1:].replace(",", ""))

    section = _single(page.select('[data-testid="opportunity-description"]'))
    eligibility = _single(section.find_all("h2", string="Eligibility"))
    extra = _single(section.find_all("h3", string="Additional information on eligibility"))
    fragments = []
    for anchor in (eligibility, extra):
        sibling = anchor.find_next_sibling()
        if not sibling or sibling.name != "div" or not _words(sibling):
            raise ValueError("Missing eligibility section")
        fragments.append(_words(sibling))
    return dict(
        id=record["id"],
        program=program,
        url=record["url"],
        deadline=deadline,
        status_as_printed="Open",
        award_min_usd=award("Award min."),
        award_max_usd=award("Award max."),
        referral=route,
        eligibility_sha256=sha256("\n".join(fragments).encode()).hexdigest(),
        response_sha256=sha256(body).hexdigest(),
    )


def review(index_bytes, matrix, raw=None):
    index = json.loads(index_bytes)
    digest = sha256(index_bytes).hexdigest()
    if raw is not None and digest != matrix["index_sha256"]:
        raise ValueError("Use the historical research snapshot for replay")
    items = {item["id"]: item for item in index["items"]}
    details = matrix["grant_reviews"]
    checked = []
    for fact in details:
        record = items.get(fact["id"])
        if record and all(record[k] == fact[k] for k in ("program", "url", "deadline")):
            checked.append(fact["id"])
        elif raw is not None:
            raise ValueError("Use the historical research snapshot for replay")
        if raw is not None:
            fingerprint = fact["response_sha256"]
            if not re.fullmatch("[a-f0-9]{64}", fingerprint):
                raise ValueError("Invalid digest")
            result = grant_fields(record, (raw / fingerprint).read_bytes())
            if any(fact[k] != value for k, value in result.items()):
                raise ValueError("Detail replay differs from review")
    return dict(
        index_sha256=digest,
        baseline=digest == matrix["index_sha256"],
        grant_id_overlap=sorted(checked),
        reviewed_grants=len(details),
        private_responses_replayed=len(checked) if raw is not None else 0,
        maritime_search=search(index),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path, help="Path to a local v1 index.json")
    parser.add_argument("--raw-grants", type=Path, help="Private historical response directory")
    args = parser.parse_args()
    result = review(args.index.read_bytes(), json.loads(MATRIX.read_bytes()), args.raw_grants)
    print(json.dumps(result, indent=2, ensure_ascii=False))
