"""The University of Tokyo's host notice refines one existing Amgen edition."""

import re

from bs4 import BeautifulSoup

from crawler.details import STOP, detail, material, money, words
from crawler.nexus import moment

SOURCE = "utokyo-amgen"
TARGET = "amgen-bf2e2650d31a4579"
URL = "https://www.u-tokyo.ac.jp/en/prospective-students/amgen_program.html"
POLICY = "https://www.u-tokyo.ac.jp/en/general/site_policy.html"
HOST_LISTING = "https://amgenscholars.com/university/the-university-of-tokyo"
END = "2027-02-01T15:00:00+09:00"
# Check the named edition, dates and application instructions together. Only flags
# and a digest travel to the public archive, never page text or a professor roster.
CHECKS = {
    "period": r"UTokyo Amgen Scholars Program Key Dates for 2027 Program Online Application "
    r"Period November 1, 2026 - February 1, 2027 3 p\.m\. JST",
    "summer": r"Program Period June 3 - August 5, 2027",
    "level": r"applicants must be undergraduate students",
    "campus": r"universities across t\s*he Asia region",
    "year": r"completed their first year of undergraduate study",
    "return": r"will resume undergraduate studies for at least 1 semester or 1 quarter",
    "english": r"If English is not your first language, and if your current degree program "
    r"is not taught in English",
    "tests": r"TOEFL iBT score of 72, an IELTS overall band score of 5\.5, Cambridge",
    "waiver": r"official university webpage confirming that the degree program is taught",
    "support": r"stipend of JPY 280,000",
    "conditions": r"reimburse both the travel expenses and stipend",
    "fare": r"round-trip airfare",
    "housing": r"off-campus residence near the Hongo",
    "insurance": r"arrange their own private health and travel insurance",
    "materials": r"Academic Transcript .{1,180} 2 Certificate of Enrollment",
    "letters": r"4 CV .{1,210} 5 Recommendation Letters Submitted through TAO, by two",
    "statement": r"statement of purpose, and questionnaire",
    "application": r"Start my application",
    "interest": r"interest in pursuing a Ph\.D",
}


def project(body):
    doc = BeautifulSoup(body, "lxml").select_one("#contents")
    text = words(doc) if doc else ""
    if (
        STOP.search(text)
        or not all(re.search(pattern, text) for pattern in CHECKS.values())
        or not doc.select_one('a[href="https://admissions-office.net/en/applicant/sign_up"]')
    ):
        raise ValueError("Check Tokyo programme scope and application terms")
    return [{"edition": "2027", "checks": list(CHECKS)}]


def attach(rows, page):
    if page["url"] != URL or page["rows"] != [{"edition": "2027", "checks": list(CHECKS)}]:
        raise ValueError("Unverified Tokyo edition")
    (row,) = [r for r in rows if r.id == TARGET]
    if row.source != "amgen" or row.url != HOST_LISTING or "2027" not in row.title:
        raise ValueError("Wrong host or edition")
    if row.deadline and row.deadline not in (END, END[:10]):
        row.conflicts.append("deadline")
    if row.status == "closed":
        row.conflicts.append("status")
    support = detail(
        page,
        "Key dates / Financial support / Eligibility / Application steps",
        facts={
            "applicants": "Individual applications via TAO, one project per student",
            "language_waiver": "First language English or documented English-medium degree",
            "apply_url": URL,
            "insurance_required": "Arrange health and travel insurance",
        },
        money=[
            money(
                "stipend",
                "JPY 280,000 for the programme",
                currency="JPY",
                minimum=280000,
                maximum=280000,
                period="programme",
                conditions="Repayment possible for non-participation",
            ),
            money("travel", "Round trip", covers="International airfare or domestic rail"),
            money("housing_support", "Off-campus accommodation"),
        ],
        materials=[
            material("transcript", "Recent transcript in English"),
            material("cv", "One-page CV"),
            material("enrollment", "University certification of enrolment"),
            material("statement", "Statement of purpose"),
            material("references", "Two references"),
            material("language", "Test scores or proof of English instruction", "conditional"),
            material("other", "Questionnaire"),
        ],
    )
    row.alternatives.append(dict(source=row.source, url=row.url, observed=row.observed))
    row.source = SOURCE
    row.url = URL
    row.observed = page["observed"]
    row.expires = support["expires"]
    row.official = True
    row.opens = "2026-11-01"
    row.deadline = END
    row.status = "closed" if moment(row.observed) >= moment(END) else "open"
    row.kind = "research internship"
    row.location = "Tokyo, Japan"
    row.organizer = "The University of Tokyo"
    row.program = "Amgen Scholars"
    row.edition = "2027"
    row.evidence = dict(
        url=URL,
        sha256=page["sha256"],
        fields=page["rows"][0],
        detail=support,
        declaration="Online application period, November 2026 to 1 February 2027 JST",
        eligibility="Undergraduates studying in eligible Asian institutions. Complete year one "
        "before the start, then return for at least one semester or quarter. "
        "Academic standing, doctoral interest and English requirements apply.",
        requirements={"project_start": "2027-06-03", "project_end": "2027-08-05"},
    )


def conditions(row, flags):
    flags.update(["bachelor", "individual", "international", "summer"])
    note = row.evidence["eligibility"]

    def unknown(field):
        return dict(op="unknown", field=field, evidence=note)

    language = row.evidence["detail"]["facts"]["language_waiver"]
    return dict(
        op="all",
        args=[
            dict(op="in", field="degree", values=["bachelor", "本科"], evidence=note),
            dict(op="in", field="enrollment", values=["enrolled", "final_year"], evidence=note),
            dict(op="in", field="graduate_before_start", values=["no"], evidence=note),
            unknown("study_country"),
            unknown("study_year"),
            unknown("applicant"),
            dict(
                op="waiver",
                args=[
                    dict(
                        op="any",
                        args=[
                            dict(op="range", field="ielts", min=5.5, evidence="IELTS overall ≥5.5"),
                            dict(op="range", field="toefl", min=72, evidence="TOEFL iBT ≥72"),
                            unknown("language"),
                        ],
                    ),
                    dict(op="in", field="english_medium", values=["yes"], evidence=language),
                ],
            ),
        ],
    )
