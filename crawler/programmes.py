"""Exact, reviewed anchors for supplementary terms and a closed call.

Responses stay private. Keep only an attested label, a short factual projection
and the page clock and digest, never open text, HTML, forms or contact data.
"""

import re
from datetime import timedelta

from bs4 import BeautifulSoup

from crawler.nexus import Record, bounds, moment

GUIDES = {
    "nsf-sstem": {
        "institution": (
            "Institutions of Higher Education (IHEs): Two- and four-year IHEs",
            "Only eligible higher education institutions submit proposals",
        ),
        "country": (
            "accredited in, and having a campus located in the U.S.",
            "US accreditation and a US campus required",
        ),
    },
    "nlnet-faq": {
        "maintenance": (
            "Pure maintenance is not eligible, but improvements on existing FLOSS projects are.",
            "Maintenance alone is ineligible. Improvements may qualify.",
        ),
    },
    "oist-support": {
        "stipend": ("2,400 JPY per working day", "JPY 2,400 per working day"),
        "travel": ("One direct round-trip air ticket", "One direct return flight"),
        "housing_support": (
            "Furnished accommodation on or off campus, funded by OIST or the research unit",
            "Furnished accommodation funded by OIST or host unit",
        ),
        "visa": ("Acquisition of Certificate of Eligibility", "Visa documentation assistance"),
        "marine_science": ("marine sciences", "Marine sciences"),
    },
    "nlnet-guide": {
        "applicants": (
            "Organizations of any type as well as individuals can apply for financial support",
            "Individuals and organisations may apply for project funding",
        ),
        "license_scope": (
            "in the case of software and/or hardware based on an adequate open license",
            "Software and hardware require a suitable open licence",
        ),
        "purpose": ("intended for peaceful and humane purposes", "Peaceful and humane purposes"),
    },
    "mozilla-2027": {
        "deadline": (
            "Letter of Intent deadline: December 17, 2026 at 11:59 PM Pacific (UTC-8)",
            "2026-12-17T23:59:00-08:00",
        ),
        "invited_deadline": (
            "Full application deadline: March 12, 2027 at 11:59 PM Pacific (UTC-8)",
            "2027-03-12T23:59:00-08:00",
        ),
        "invitation": (
            "only a small number of shortlisted applicants invited to submit a full application",
            "The second round is by invitation only",
        ),
        "nomination_optional": (
            "Anyone can apply directly. Nominations are an extra route",
            "Direct applications permitted at first stage",
        ),
        "stipend": (
            "$125,000 USD in total, as a $100,000 stipend and a $25,000 project budget",
            "Independent track only, USD 100,000 stipend",
        ),
        "budget": (
            "$125,000 USD in total, as a $100,000 stipend and a $25,000 project budget",
            "Independent track only, USD 25,000 project budget",
        ),
    },
}


def extract(key, body):
    text = " ".join(BeautifulSoup(body, "lxml").stripped_strings)
    text = re.sub(r"\s+", " ", text)
    facts = {k: label for k, (anchor, label) in GUIDES[key].items() if anchor in text}
    return [{"facts": facts}] if facts else []


def verified_facts(key, raw):
    facts = raw["facts"]
    if not facts or any(GUIDES[key][k][1] != v for k, v in facts.items()):
        raise ValueError("Unrecognized programme terms")
    return facts


def attach(key, rows, page):
    (raw,) = page["rows"]
    facts = verified_facts(key, raw)
    source = {
        "oist-support": "oist",
        "nlnet-guide": "nlnet",
        "nlnet-faq": "nlnet",
        "nsf-sstem": "simpler-grants",
    }[key]
    for row in rows:
        if row.source != source or row.status in {"unavailable", "closed"}:
            continue
        if key == "nsf-sstem" and (
            row.program != "25-514"
            or "(S-STEM)" not in row.title
            or row.organizer != "U.S. National Science Foundation"
        ):
            continue
        # A date without a clock can already have elapsed in some civil time zones.
        if not row.deadline or bounds(row.deadline)[0] <= moment(page["observed"]):
            continue
        row.evidence.setdefault("guides", {})[key] = {
            "url": page["url"],
            "observed": page["observed"],
            "sha256": page["sha256"],
            "expires": (moment(page["observed"]) + timedelta(hours=36)).isoformat(),
            "facts": facts,
        }


def mozilla(raw, page, common):
    facts = verified_facts("mozilla-2027", raw)
    # The full-application stage is invitation only. It must never extend first-round access.
    if "invitation" not in facts or moment(facts["deadline"]) >= moment(page["observed"]):
        raise ValueError("Unconfirmed first round")
    common["evidence"]["requirements"] = facts
    common["official"] = True
    return Record(
        **common,
        id="mozilla-fellowship-2027",
        title="Mozilla Fellowship 2027",
        organizer="Mozilla Foundation",
        kind="fellowship",
        series="Mozilla Fellowship",
        edition="2027",
        url=page["url"],
        status="closed",
        deadline=facts["deadline"],
    )
