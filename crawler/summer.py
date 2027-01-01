"""Summer research admissions with explicit, scoped editions. No automatic year rollover."""

from datetime import timedelta

from bs4 import BeautifulSoup

from crawler.details import STOP, detail, material, money, words
from crawler.nexus import Record, moment

WHOI = "whoi-ssf"
BASE = "https://www.whoi.edu/what-we-do/educate/undergraduate-programs/summer-student-fellowship/"
HKU = "hku-srp"
URLS = {
    WHOI: (BASE, BASE + "ssf-admissions/", BASE + "ssf-faqs/"),
    HKU: (
        "https://gradsch.hku.hk/news_and_events/news_and_future_events/summer-research-programme-2027",
    ),
}
# The admissions page embeds a static public application campaign link. Do not fetch
# the login form, copy any cookies, or derive a URL from a user-provided identifier.
PORTAL = "https://apply.whoi.edu/apply/?sr=62a67d75-da6d-4096-a44a-dc44ceb36e6d"
# The initial projection retained only a subset of the admissions headings.
# Additional facts independently checked in this exact 2027 response expire
# with the same observation. A different page needs a fresh review.
WHOI_ADMISSIONS_2027 = "3f150db21a075c92bb28ee783c7dea8f35cd23b99ac03419615a770c8eb8b424"
EDITION = {
    BASE: {
        "open": "The application for Summer 2027 is now open! Apply by February 1.",
    },
    URLS[WHOI][1]: {
        "level": "awarded to undergraduate students who will have completed their junior year",
        "graduation": "Students who will graduate before the fellowship begins are not eligible",
        "interest": "interest in the ocean sciences, oceanographic engineering, or marine policy",
        "required": "the following are required. All documents are submitted through "
        "the application",
        "cv": "A current CV or resume",
        "transcript": "A current unofficial transcript",
        "official": "An Official Transcript will be required from any applicant who receives",
        "letters": "Two letters of recommendation",
        "cycle": "specific posted projects for 2027",
        "deadline": "Completed applications must be submitted by 11:59pm EST, February 1",
    },
    URLS[WHOI][2]: {
        "deadline": "When is the application deadline? February 1, 2027 (11:59 PM EST).",
        "stipend": "The stipend for the summer of 2027 is $743 per week.",
        "travel": "A travel allowance of up to $740 is also provided.",
        "housing": "Institution housing is provided for all Fellowship recipients.",
        "international": "International students may apply but participation will be dependent on "
        "any visa, travel, or research security restrictions.",
        "tax": "a 14% U.S. Federal income tax on stipend payments, travel allowances and the "
        "fair-market value of their WHOI housing",
    },
    URLS[HKU][0]: {
        "name": "Summer Research Programme 2027",
        "international": "for elite students around the world",
        "start": "The online application system will be open from January 4, 2027 "
        "(10am Hong Kong Time GMT+8) to February 3, 2027 (5pm Hong Kong Time GMT+8).",
        "fee": "The application fee (non-refundable) is HK$300.",
        "cost": "A scholarship of HK$10,000",
        "condition": "awarded to each participant upon successful completion of the Programme",
        "limit": "The amount may be adjusted pending approval of budget.",
        "undergraduate": "Outstanding undergraduate students in year 3 and year 4",
        "alternative": "you are encouraged to submit an application though senior years’ "
        "undergraduate students might have a slightly higher priority",
        "master": "Outstanding students in Master’s degree programme",
        "documents": "Required information/documents for the online application",
        "statement": "Personal statement (300-500 words)",
        "proposal": "Research interest (100-200 words)",
        "cv": "your CV highlighting your academic achievement",
        "transcript": "final/latest transcript and certificate of your Bachelor’s programme",
        "language": "You can still apply for the Summer Research Programme if you have not yet "
        "taken the English Language proficiency test",
        "photo": "passport size photo",
    },
}


def page(key, body, *, stats=None):
    soup = BeautifulSoup(body, "lxml")
    text = words((soup.select_one("main") or soup) if key == HKU else soup)
    if STOP.search(text):
        raise ValueError("Review changes to the application window")
    titles = {BASE: "Summer Student Fellowship", URLS[WHOI][1]: "Admissions", URLS[WHOI][2]: "FAQs"}
    for url in URLS[key]:
        if key == WHOI and (
            not soup.title
            or words(soup.title) != titles[url] + " | Woods Hole Oceanographic Institution"
        ):
            continue
        anchors = EDITION[url]
        if all(anchor in text for anchor in anchors.values()):
            if url == URLS[WHOI][1] and not soup.find("a", href=PORTAL):
                raise ValueError("WHOI application route changed")
            if url == URLS[WHOI][1] and stats is not None:
                # Extra anchors travel inside the digest-bound page projection.
                # The primary fields can still be replayed from older receipts.
                header = "Research statement questions - Short essay questions within"
                start = text.partition(header)[2]
                if (
                    start
                    and start.partition("Questions can be directed to")[0].count("(200 words max)")
                    == 5
                ):
                    stats["research_answers"] = {"questions": 5, "max_words": 200}
                if (
                    "you may submit the name of one additional recommender for a maximum of 3"
                    in text
                ):
                    stats["optional_third_recommender"] = True
            return [dict(anchors=list(anchors))]
    raise ValueError("Summer terms or edition changed")


def verified(pages, key):
    for index, (url, evidence) in enumerate(zip(URLS[key], pages, strict=True)):
        if (
            evidence["url"] != url
            or evidence["rows"] != [dict(anchors=list(EDITION[url]))]
            or (
                index
                and not timedelta()
                <= moment(evidence["observed"]) - moment(pages[index - 1]["observed"])
                <= timedelta(minutes=15)
            )
        ):
            raise ValueError("Inconsistent summer evidence")


def whoi_record(pages):
    verified(pages, WHOI)
    call, admissions, faq = pages
    proof = detail(
        admissions,
        "Admissions / Requirements",
        facts={"apply_url": PORTAL, "applicants": "Individual undergraduate applications"},
        materials=[
            material("cv", "Current CV or résumé"),
            material("transcript", "Unofficial transcript (PDF)"),
            material("transcript", "Official transcript if awarded", "later"),
            material("references", "Two recommendation letters"),
        ],
    )
    reviewed = admissions["sha256"] == WHOI_ADMISSIONS_2027
    if reviewed or admissions.get("research_answers") == {"questions": 5, "max_words": 200}:
        proof["materials"].append(
            material("other", "Five research statement responses, up to 200 words each")
        )
    if reviewed or admissions.get("optional_third_recommender") is True:
        proof["materials"].append(
            material("references", "Name a third recommender (three total at most)", "optional")
        )
    support = detail(
        faq,
        "FAQs / Deadline, international applicants and stipend",
        facts={
            "international": "International applicants: visa, travel and research "
            "security checks apply",
            "tax": "International: 14% US withholding on stipend, travel and housing value",
        },
        money=[
            money(
                "stipend",
                "USD 743 weekly",
                currency="USD",
                minimum=743,
                maximum=743,
                period="week",
                applies_to="Fellows",
            ),
            money("travel", "Travel support up to USD 740", currency="USD", maximum=740),
            money("housing_support", "Institutional housing provided", applies_to="Fellows"),
        ],
    )
    deadline = "2027-02-01T23:59:00-05:00"
    proof["support"] = support
    observed = moment(call["observed"])
    return Record(
        id="whoi-ssf-2027",
        source=WHOI,
        series=WHOI,
        edition="2027",
        official=True,
        title="WHOI Summer Student Fellowship 2027",
        organizer="Woods Hole Oceanographic Institution",
        location="Woods Hole, USA",
        kind="research internship",
        field="Oceanographic engineering, ocean sciences, marine policy",
        url=BASE,
        deadline=deadline,
        status="open" if observed < moment(deadline) else "closed",
        observed=faq["observed"],
        expires=(observed + timedelta(hours=36)).isoformat(),
        evidence={
            "url": BASE,
            "sha256": call["sha256"],
            "fields": call["rows"][0],
            "observed": call["observed"],
            "declaration": EDITION[BASE]["open"],
            "eligibility": "Undergraduate, junior year completed by the start. "
            "Graduating before the start disqualifies. Interest in ocean science, "
            "engineering or marine policy required.",
            "detail": proof,
        },
        rules={"funding": {"allow": ["funded"], "evidence": "Weekly stipend, travel and housing"}},
    )


def hku_record(page):
    verified([page], HKU)
    start = "2027-01-04T10:00:00+08:00"
    end = "2027-02-03T17:00:00+08:00"
    observed = moment(page["observed"])
    facts = detail(
        page,
        "Online Application / Eligibility / FAQ 1 & 2",
        facts={
            "applicants": "Undergraduate and master's students may submit an application",
            "international": "Students worldwide",
            "scholarship": "HKD 10,000 on successful completion, subject to budget approval",
        },
        money=[
            money(
                "application_fee",
                "HKD 300 non-refundable application fee",
                currency="HKD",
                minimum=300,
                maximum=300,
                period="application",
            ),
            money(
                "scholarship",
                "HKD 10,000 on completion, subject to budget approval",
                currency="HKD",
                minimum=10000,
                maximum=10000,
                guaranteed=False,
                conditions="Successful completion and budget approval",
            ),
        ],
        materials=[
            material("statement", "Personal statement, 300–500 words"),
            material("other", "Research interests, 100–200 words"),
            material("photo", "Passport-size photograph"),
            material("cv", "CV"),
            material("transcript", "Undergraduate transcript and certificate"),
            material(
                "language",
                "Check test evidence with HKU, FAQ allows submission without it",
                "conditional",
            ),
        ],
    )
    # The target year and GPA listed by HKU are not absolute criteria (FAQ 1).
    return Record(
        id="hku-srp-2027",
        source=HKU,
        series=HKU,
        edition="2027",
        official=True,
        title="HKU Summer Research Programme 2027",
        organizer="The University of Hong Kong",
        location="Hong Kong",
        kind="research internship",
        url=page["url"],
        opens=start,
        deadline=end,
        status="upcoming"
        if observed < moment(start)
        else "open"
        if observed < moment(end)
        else "closed",
        observed=page["observed"],
        expires=facts["expires"],
        evidence={
            "url": page["url"],
            "sha256": page["sha256"],
            "fields": page["rows"][0],
            "declaration": "HKU 2027 online application period, Hong Kong time",
            "eligibility": "Target: outstanding undergraduates or master's students. "
            "Year 2 exceptions possible. Check selection criteria.",
            "detail": facts,
        },
        rules={
            "fee": {"allow": ["paid"], "exclusive": True, "evidence": "HKD 300 application fee"}
        },
    )


def conditions(row, flags):
    flags.update(["individual", "international", "bachelor"])
    if row.source == HKU:
        flags.update(["master", "funded"])
        return dict(op="unknown", field="applicant", evidence=row.evidence["eligibility"])
    proof = row.evidence["detail"]
    terms = dict(
        evidence=row.evidence["eligibility"], observed=proof["observed"], expires=proof["expires"]
    )
    security = proof["support"]
    return dict(
        op="all",
        args=[
            dict(op="in", field="degree", values=["bachelor", "本科"], **terms),
            dict(op="in", field="enrollment", values=["enrolled", "final_year"], **terms),
            dict(op="in", field="graduate_before_start", values=["no"], **terms),
            dict(op="unknown", field="study_year", **terms),
            dict(op="unknown", field="discipline", **terms),
            dict(
                op="unknown",
                field="visa",
                evidence=security["facts"]["international"],
                observed=security["observed"],
                expires=security["expires"],
            ),
        ],
    )
