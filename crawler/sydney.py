"""Two named research scholarships with a rolling dates table and a specific application."""

import re

from bs4 import BeautifulSoup

from crawler.details import STOP, detail, material, money, words
from crawler.nexus import Record

SOURCE = "sydney-engineering"
POLICY = "https://www.sydney.edu.au/disclaimer.html"
BASE = "https://www.sydney.edu.au/scholarships/b/"
FORM = "https://sydneyuniversity.formstack.com/forms/"
PAGES = {
    "copper": (
        BASE + "scholarship-in-novel-high-performance-copper-based-materials-.html",
        FORM + "sc4030",
        "Scholarship in Novel High-Performance Copper-Based Materials",
    ),
    "thales": (
        BASE + "thales-scholarship-of-energy-harvesting.html",
        FORM + "thales_scholarship",
        "Thales Scholarship of Energy Harvesting",
    ),
}
URLS = tuple(entry[0] for entry in PAGES.values())
SHARED = [
    "2. Eligibility",
    "unconditional offer of admission",
    "currently enrolled to study full-time",
    "3. Selection Criteria",
    "area of study and/or research proposal",
    "nomination of the relevant research supervisor",
    "4. Value",
    "Stipend rate",
    "indexed on 1 January",
    "satisfactory academic performance",
    "successful international applicant",
]
LIMITS = {
    "copper": [
        "Master’s by Research or PhD",
        "Honours degree (First Class or Second Class Upper)",
        "curriculum vitae",
        "a personal statement",
        "part-time enrolment",
        "50%",
    ],
    "thales": [
        "a PhD within the School of Electrical",
        "prior to applying",
        "Thales Australia Limited",
        "12 research periods",
        "up to 2 research periods",
        "$5000 per annum",
        "reimbursed to the student upon the provision of receipts",
        "$35,950",
    ],
}


def project(body):
    doc = BeautifulSoup(body, "lxml")
    table = doc.select_one("table")
    text = words(doc)
    if (
        not table
        or STOP.search(text)
        or re.search(
            r"\b(?:closed|cancelled|no longer accepting|applications on hold)\b", text, re.I
        )
    ):
        raise ValueError("Check scholarship status")
    labels = [words(c) for c in table.select("tr:first-child th, tr:first-child td")]
    dates = [re.sub("[- ]", "", words(c)).lower() for c in table.select("tr:last-child td")][-2:]
    if labels != ["Value", "Eligibility", "Open date", "Close date"] or dates != ["ongoing"] * 2:
        raise ValueError("Missing explicit rolling window")
    for key, (_, form, title) in PAGES.items():
        if (
            title in text
            and doc.find("a", href=form)
            and all(anchor.casefold() in text.casefold() for anchor in SHARED + LIMITS[key])
        ):
            return [
                {
                    "award": key,
                    "window": "ongoing",
                    "terms": ["eligibility", "selection", "value", "portal"],
                }
            ]
    raise ValueError("Unverified application or changed scholarship terms")


def record(page):
    (raw,) = page["rows"]
    key = raw["award"]
    url, form, title = PAGES[key]
    if page["url"] != url or raw != {
        "award": key,
        "window": "ongoing",
        "terms": ["eligibility", "selection", "value", "portal"],
    }:
        raise ValueError("Wrong scholarship or evidence")
    copper = key == "copper"
    criteria = (
        "Research master's or PhD in Engineering. Relevant honours (first or upper second) "
        "or equivalent. Copper alloys and additive manufacturing."
        if copper
        else "PhD in Electrical and Information Engineering. IoT energy harvesting with Thales. "
        "Check project fit with the supervisor before applying."
    )
    note = (
        "Sydney admission offer without conditions or current enrolment. "
        "Full time, check approved exceptions. " + criteria + " Supervisor nomination at selection."
    )
    documents = [
        material("proposal", "Research proposal or study area assessed at selection", "conditional")
    ]
    if copper:
        documents += [
            material("cv", "CV considered at selection", "later"),
            material("statement", "Personal statement considered at selection", "later"),
        ]
    terms = detail(
        page,
        "Highlights / How to apply / Terms 2–4",
        facts={
            "rolling": "Ongoing applications",
            "apply_url": form,
            "applicants": "Students apply directly. Supervisor nomination at selection.",
        },
        materials=documents,
        money=[
            money(
                "stipend",
                "Indexed RTP stipend",
                currency="AUD",
                period="annual",
                conditions="Satisfactory progress. Approved overseas part-time rate is 50%."
                if copper
                else "Satisfactory progress. Three years plus possible six-month extension.",
            ),
            money(
                "scholarship",
                "Course fees and SSAF for international recipients",
                applies_to="Successful international applicants",
                conditions="Duration and progress limits apply",
            ),
        ],
    )
    if not copper:
        terms["money"].append(
            money(
                "reimbursement",
                "AUD 5,000 operating expenses per year",
                currency="AUD",
                maximum=5000,
                period="annual",
                method="Reimbursement through supervisor",
                conditions="Receipts required during stipend period",
                guaranteed=False,
            )
        )
        terms["facts"]["stipend_basis"] = (
            "Highlights give AUD 35,950. Use the indexed RTP rate in the award terms. "
            "Confirm the current amount."
        )
    return Record(
        id="sydney-" + key,
        title=title,
        source=SOURCE,
        url=url,
        kind="scholarship",
        organizer="University of Sydney",
        location="Sydney, Australia",
        field="Materials engineering" if copper else "Energy harvesting",
        observed=page["observed"],
        expires=terms["expires"],
        official=True,
        status="open",
        evidence=dict(
            url=url,
            sha256=page["sha256"],
            fields=raw,
            declaration="Open and close dates both marked ongoing. Named application link.",
            eligibility=note,
            detail=terms,
        ),
    )


def conditions(row, flags):
    flags.update(["international", "individual"])
    note = row.evidence["eligibility"]
    targets = ["phd"]
    if row.id == "sydney-copper":
        targets.append("master")
    # A prospective student may hold an offer without current full-time enrolment.
    return {
        "op": "all",
        "args": [
            dict(op="in", field="target_degree", values=targets, evidence=note),
            dict(op="unknown", field="enrollment", evidence=note),
            dict(op="unknown", field="discipline", evidence=note),
            dict(op="unknown", field="nomination", evidence=note),
        ],
    }
