"""Source-specific evidence from an application guide, live form or a single listing.

The external pages are never published. Closed vocabularies and exact scopes let the
receipt replay reconstruct the same requirements without storing free-form descriptions.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from bs4 import BeautifulSoup

from crawler.nexus import Record, moment

KAUST = "kaust-vsrp"
KAUST_GUIDE = "https://admissions.kaust.edu.sa/study/internships"
KAUST_LIST = "https://admissions.kaust.edu.sa/internship/search"
PROJECT = re.compile(re.escape(KAUST_LIST) + r"/project/[a-z0-9_()-]{1,220}")
# Keys identify reviewed anchors, values are local summaries, never inferred from a title.
VSRP = {
    "rolling": ("Application deadlines: All year round", "Year-round applications"),
    "projects": (
        "Apply for our VSRP internship on the Project page which lists over 100 "
        "active projects spanning STEM disciplines.",
        "VSRP accepts applications for specific projects in this directory",
    ),
    "applicants": (
        "Interested students can apply to a specific project via the ‘Apply’ button",
        "Students apply individually through their selected project",
    ),
    "degree": (
        "Undergraduate students in 3rd year or above and master’s students.",
        "Undergraduates from year 3 or master's students",
    ),
    "graduates": (
        "completed your degree within one year of the internship start date",
        "Graduates may apply within one year of completion. Check dates with KAUST.",
    ),
    "excluded": (
        "Current PhD candidates, KAUST students or KAUST alumni are not eligible to apply.",
        "Current PhD candidates, KAUST students and KAUST alumni excluded",
    ),
    "gpa": ("Minimum GPA: 3.5 on a 4-point scale (or equivalent).", "GPA ≥3.5/4 or equivalent"),
    "ielts": (
        "IELTS score of 6.5 overall, with at least 6 in all individual sections.",
        "IELTS ≥6.5 overall with ≥6 in each section",
    ),
    "language_waiver": (
        "An English test score is not required if you earned a degree through in-person study "
        "at an accredited institution in the United States, Canada, the United Kingdom, "
        "Ireland, Australia, New Zealand.",
        "Exemption for an in-person degree from an accredited US, CA, UK, IE, AU or NZ institution",
    ),
    "language": (
        "Yes, you may submit your application without an English test score.",
        "English proof may follow submission. Other tests and exemptions are available.",
    ),
    "application_fee": (
        "There is no application fee for internship applications.",
        "No application fee",
    ),
    "funding": ("VSRP internship is a fully funded program.", "Fully funded"),
    "stipend": ("USD $1000 Monthly Stipend", "USD 1,000 per month"),
    "travel": ("Airfare to KAUST and back", "Round-trip airfare"),
    "housing_support": ("Private Bedroom/Bathroom", "Private room and bathroom"),
    "transcript": (
        "Official Transcript(s) in English for all degrees",
        "Official transcripts in English",
    ),
    "references": (
        "1 letter of recommendation from a Faculty member at your current institution is required",
        "One recommendation from current faculty",
    ),
    "id": (
        "Valid Passport with at least 6 months validity",
        "Passport valid for at least 6 months",
    ),
    "statement": ("Statement of Purpose", "Statement of purpose"),
    "cv": ("Curriculum Vitae (CV)", "CV"),
    "limit": (
        "You can only submit 1 application at a time to KAUST.",
        "One concurrent application per person",
    ),
}
DOCUMENTS = ("cv", "transcript", "id", "references", "statement")
STOP = re.compile(
    r"\b(?:not (?:currently )?(?:open|accepting applications)|(?:applications?|submissions?|"
    r"(?:this |the )?(?:project|program(?:me)?|call)) (?:are |have |is |has |been |now |"
    r"currently |temporarily )*(?:closed|suspended|cancelled|canceled|paused|withdrawn))\b",
    re.I,
)


def words(node):
    return " ".join(" ".join(node.stripped_strings).split())


def kaust_page(body):
    soup = BeautifulSoup(body, "lxml")
    main = soup.select_one("main")
    if not main:
        raise ValueError("Missing programme scope")
    total = main.select_one(".search-result-count")
    if not total:
        text = words(main)
        if (
            STOP.search(text)
            or not main.find("a", href=[KAUST_LIST, "/internship/search"])
            or "Documents Required" not in text
            or "Entry Requirements" not in text
        ):
            raise ValueError("Unconfirmed VSRP application cycle")
        found = [k for k, (anchor, _) in VSRP.items() if anchor in text]
        if found != list(VSRP):
            raise ValueError("Review changed VSRP terms")
        return [dict(anchors=found)]
    if words(main.select_one("h1") or main) != "Find a Project":
        raise ValueError("Unexpected directory")
    records = []
    for link in main.select("a[data-publish-date]"):
        url = link.get("href")
        titles = link.select("h4")
        if not PROJECT.fullmatch(url or "") or len(titles) != 1:
            raise ValueError("Unidentified VSRP project")
        program = ""
        for item in link.select(".isotope-grid__classifications"):
            fields = item.find_all("div", recursive=False)
            if len(fields) == 2 and words(fields[0]) == "Program:":
                program = words(fields[1])
        records.append(
            dict(
                url=url,
                title=words(titles[0]),
                program=program,
                posted=link["data-publish-date"],
                suspended=bool(STOP.search(words(link))),
            )
        )
    if not records or len(records) != int(words(total)):
        raise ValueError("Incomplete VSRP directory")
    return records


def material(kind, summary, status="required"):
    return dict(kind=kind, label=summary, status=status)


def money(
    kind,
    label,
    *,
    currency=None,
    minimum=None,
    maximum=None,
    period=None,
    guaranteed=None,
    separate_application=None,
    method=None,
    covers=None,
    applies_to=None,
    conditions=None,
):
    """Null is unknown, including the currency of a fee explicitly waived."""
    return {
        "kind": kind,
        "label": label,
        "currency": currency,
        "min": minimum,
        "max": maximum,
        "period": period,
        "guaranteed": guaranteed,
        "separate_application": separate_application,
        "method": method,
        "covers": covers,
        "applies_to": applies_to,
        "conditions": conditions,
    }


def detail(page, locator, *, materials=(), money=(), facts=None):
    return {
        "url": page["url"],
        "sha256": page["sha256"],
        "observed": page["observed"],
        "expires": (moment(page["observed"]) + timedelta(hours=36)).isoformat(),
        "section": locator,
        "materials": list(materials),
        "money": list(money),
        "facts": facts or {},
    }


def kaust_records(pages, uid):
    """Require both documents in the same direct run, in order, with no partial joins."""
    guide, catalog = pages
    if (
        guide["url"] != KAUST_GUIDE
        or catalog["url"] != KAUST_LIST
        or guide["rows"] != [dict(anchors=list(VSRP))]
        or not timedelta()
        <= moment(catalog["observed"]) - moment(guide["observed"])
        <= timedelta(minutes=5)
    ):
        raise ValueError("Inconsistent VSRP evidence")
    facts = {k: v[1] for k, v in VSRP.items()}
    terms = detail(
        guide,
        "Entry Requirements / Documents Required / Cost of Study / Internship FAQs",
        facts={
            k: facts[k]
            for k in ("rolling", "projects", "applicants", "limit", "language_waiver", "funding")
        },
        money=[
            money(
                "application_fee",
                facts["application_fee"],
                minimum=0,
                maximum=0,
                period="application",
            ),
            money(
                "stipend",
                facts["stipend"],
                currency="USD",
                minimum=1000,
                maximum=1000,
                period="month",
                applies_to="VSRP interns",
            ),
            money("travel", facts["travel"], covers="Return flight", applies_to="VSRP interns"),
            money("housing_support", facts["housing_support"], applies_to="VSRP interns"),
        ],
        materials=[material(k, facts[k]) for k in DOCUMENTS]
        + [material("language", facts["language"], "later")],
    )
    seen = set()
    observed = moment(catalog["observed"])
    if not 1 <= len(catalog["rows"]) <= 500:
        raise ValueError("Unexpected directory size")
    for raw in catalog["rows"]:
        url = raw["url"]
        published = datetime.fromisoformat(raw["posted"])
        if (
            set(raw) != {"url", "title", "program", "posted", "suspended"}
            or not PROJECT.fullmatch(url)
            or url in seen
            or type(raw["suspended"]) is not bool
            or len(raw["title"]) > 240
            or len(raw["program"]) > 100
            or published.date() > observed.date() + timedelta(days=1)
        ):
            raise ValueError("Invalid VSRP project")
        seen.add(url)
        proof = {
            "url": catalog["url"],
            "sha256": catalog["sha256"],
            "fields": raw,
            "eligibility": " · ".join(
                facts[k] for k in ("degree", "graduates", "excluded", "gpa", "limit")
            ),
            "detail": terms | {"facts": terms["facts"] | {"apply_url": url}},
        }
        if not raw["suspended"]:
            proof["declaration"] = facts["projects"] + " · " + facts["rolling"]
        yield Record(
            id=uid(KAUST, url),
            source=KAUST,
            url=url,
            title=raw["title"],
            field=raw["program"],
            kind="research internship",
            program="Visiting Student Research Program (VSRP)",
            organizer="KAUST",
            location="Saudi Arabia",
            observed=catalog["observed"],
            expires=terms["expires"],
            official=True,
            status="unknown" if raw["suspended"] else "open",
            evidence=proof,
            rules={
                "fee": {"allow": ["free"], "evidence": facts["application_fee"]},
                "funding": {"allow": ["funded"], "evidence": facts["funding"]},
            },
        )


def kaust_conditions(row, flags):
    """Compiled requisites stay scoped to the guide, including alternatives and unknowns."""
    flags.update(["individual", "bachelor", "master"])
    evidence = row.evidence["detail"]
    clock = {k: evidence[k] for k in ("observed", "expires")}

    def test(op, field, key, **kwargs):
        return dict(op=op, field=field, evidence=VSRP[key][1], **kwargs, **clock)

    def group(op, *args):
        return dict(op=op, args=list(args))

    def has(field, key, *values):
        return test("in", field, key, values=list(values))

    scale = test("range", "gpa_scale", "gpa", min=4, max=4)
    # The FAQ allows recent graduates. A year alone cannot establish a 12-month interval.
    degree = group(
        "any",
        group(
            "all",
            has("degree", "degree", "bachelor", "本科"),
            has("enrollment", "degree", "enrolled", "final_year"),
            test("range", "study_year", "degree", min=3),
        ),
        group(
            "all",
            has("degree", "degree", "master", "硕士"),
            has("enrollment", "degree", "enrolled", "final_year"),
        ),
        group(
            "all",
            has("enrollment", "graduates", "graduate"),
            test("unknown", "graduation_year", "graduates"),
        ),
    )
    # We cannot compare the TOEFL 1-6 scale against a 0-120 profile or infer that a
    # degree was accredited, in-person or from a particular country from nationality.
    language = group(
        "waiver",
        group(
            "any",
            group(
                "all",
                test("range", "ielts", "ielts", min=6.5),
                test("range", "ielts_component", "ielts", min=6),
            ),
            test("unknown", "language", "language"),
        ),
        test("unknown", "language", "language_waiver"),
    )
    return group(
        "all",
        degree,
        has("kaust_affiliation", "excluded", "no"),
        group(
            "not",
            group(
                "all",
                has("degree", "excluded", "phd", "博士"),
                has("enrollment", "excluded", "enrolled", "final_year"),
            ),
        ),
        group("if", scale, test("range", "gpa", "gpa", min=3.5)),
        group("if", group("not", scale), test("unknown", "gpa", "gpa")),
        language,
        test("unknown", "applicant", "limit"),
    )


# UKRI publishes a short eligibility statement in the same entry as the status
# and dates. Limit geographic tests to a mandatory, non-disjunctive sentence.
UK_BASE = re.compile(
    r"You must be based at a UK research organisation eligible for "
    r"(?:(?:[A-Za-z ]+ \()?(?:[A-Z]{3,7})\)? )?funding\.",
    re.I,
)
INVITE = {
    "By invitation only.",
    "This is an invite-only funding opportunity.",
    "This funding opportunity is only for invited applicants.",
    "You can apply for funding if you are invited and are a member of science parties "
    "for IODP3 drilling expeditions and SPARC projects.",
}
UK_LIMITS = {
    "Total fund": "Programme budget",
    "Award range": "Project award range",
    "Maximum award": "Project funding ceiling",
    "Minimum award": "Project funding floor",
}


def ukri_signals(section, fields):
    content = section.select_one(".entry-content")
    if not content:
        return {}
    signals = {}
    lines = [words(p) for p in content.select("p")]
    if len(lines) > 50:
        return {}
    for line in lines:
        if UK_BASE.fullmatch(line) and not re.search(
            r"\b(?:except|exception|alternatively|exempt|waiv\w+|or eligible)\b",
            words(content),
            re.I,
        ):
            signals["institution"] = line
        for invitation in sorted(INVITE):
            if line == invitation or line.endswith(". " + invitation):
                signals["invited"] = invitation
        if STOP.search(line):
            signals["suspended"] = True
        if "No funding is provided." in line:
            signals["no_funding"] = True
    for key in UK_LIMITS:
        value = fields.get(key, "")
        if re.fullmatch(r"£[1-9][\d,]{0,18}(?: - £[1-9][\d,]{0,18})?", value):
            signals[key] = value
    return {"signals": signals} if signals else {}


def ukri_proof(raw, page, proof):
    signals = raw.get("signals", {})
    if not signals:
        return
    if set(signals) - set(UK_LIMITS) - {"invited", "institution", "suspended", "no_funding"}:
        raise ValueError("Unexpected UKRI requirement")
    terms = []
    if "institution" in signals:
        if not UK_BASE.fullmatch(signals["institution"]):
            raise ValueError("Unreviewed UKRI restriction")
        terms.append(signals["institution"])
    if "invited" in signals:
        if signals["invited"] not in INVITE:
            raise ValueError("Unreviewed invitation")
        proof["applicant_restriction"] = signals["invited"]
        terms.append(signals["invited"])
    if terms:
        proof["eligibility"] = " · ".join(terms)
    amounts = []
    for key, label in UK_LIMITS.items():
        if key not in signals or signals.get("no_funding"):
            continue
        values = signals[key].split(" - ")
        if len(values) != (2 if key == "Award range" else 1) or not all(
            re.fullmatch(r"£[1-9]\d{0,2}(?:,\d{3})*", v) for v in values
        ):
            continue
        nums = [int(v[1:].replace(",", "")) for v in values]
        if nums[0] > nums[-1]:
            continue
        amounts.append(
            money(
                "budget"
                if key == "Total fund"
                else "funding_cap"
                if key == "Maximum award"
                else "grant",
                label + ": " + signals[key],
                currency="GBP",
                minimum=nums[0] if key != "Maximum award" else None,
                maximum=nums[-1] if key != "Minimum award" else None,
                applies_to="Programme" if key == "Total fund" else "Project",
            )
        )
    proof["detail"] = detail(page, raw["url"] + " · Funding finder / summary", money=amounts)


def ukri_conditions(row):
    keys = row.evidence["fields"]["signals"]
    tests = []
    if "institution" in keys:
        tests.append(
            dict(
                op="in",
                field="institution_country",
                values=["uk", "gb", "united kingdom", "英国"],
                evidence=keys["institution"],
            )
        )
    if "invited" in keys:
        tests.append(dict(op="in", field="invited", values=["yes"], evidence=keys["invited"]))
    if not tests:
        return None
    # Never convert host organisation into nationality or direct individual eligibility.
    tests.append(
        dict(
            op="unknown",
            field="institution_type" if "institution" in keys else "applicant",
            evidence=row.evidence["eligibility"],
        )
    )
    return dict(op="all", args=tests)


def nlnet_call(soup, line):
    """Match the separate dated invitation to the active funding form, not just its URL."""
    headline = re.fullmatch(
        r"Next deadline: (\w+ \d+) ?(?:st|nd|rd|th) (20\d\d) \d\d:\d\d CET(?: \(noon\))?",
        line,
    )
    form = soup.select_one('form[action="request-submit.cgi"]')
    if not headline or not form or STOP.search(words(soup)):
        return {}
    invitation = f"Submit your proposals. Next deadline {headline[1]}, {headline[2]}"
    if not any(
        words(a) == invitation and re.fullmatch(r"/news/20\d\d/20\d{6}-call\.html", a["href"])
        for a in soup.select("a[href]")
    ):
        return {}
    if not form.select_one('input[type="submit"][value="Submit proposal!"]:not([disabled])'):
        return {}
    marks = {"invitation": invitation}
    if form.select_one('option[value="Individual"]:not([disabled])'):
        marks["individual"] = True
    if all(
        form.select_one(f'textarea[name="{name}"][required]')
        for name in ("abstract", "use", "comparison")
    ):
        marks["proposal"] = True
    if "Attachments are not needed" in words(form):
        marks["optional_attachment"] = True
    if "Between € 5 000 and € 50 000 for a first grant." in words(form):
        marks["first_grant"] = True
    return {"call": marks}


def nlnet_proof(raw, page, proof, common, end):
    call = raw.get("call", {})
    if not call:
        return
    expected = f"Submit your proposals. Next deadline {end.strftime('%B')} {end.day}, {end.year}"
    if call.get("invitation") != expected or any(
        k not in {"proposal", "individual", "first_grant", "optional_attachment"}
        or value is not True
        for k, value in call.items()
        if k != "invitation"
    ):
        raise ValueError("Unconfirmed invitation")
    if not raw.get("requirements", {}).get("funding"):
        return
    common["official"] = True
    if moment(page["observed"]) < end:
        proof["declaration"] = expected
        common["status"] = "open"
    docs = []
    terms = {"apply_url": page["url"]}
    if call.get("proposal"):
        docs.append(material("proposal", "Project summary, budget breakdown and comparison"))
    if call.get("optional_attachment"):
        docs.append(material("other", "Supplementary attachments", "optional"))
    if call.get("individual"):
        terms["applicants"] = "Individual option on the proposal form"
    amounts = []
    if call.get("first_grant"):
        amounts.append(
            money(
                "grant",
                "First project grant: EUR 5,000 to 50,000",
                currency="EUR",
                minimum=5000,
                maximum=50000,
                applies_to="First grant",
                guaranteed=False,
            )
        )
    proof["detail"] = detail(
        page,
        "Apply for a grant / Proposed effort / Contact information",
        facts=terms,
        materials=docs,
        money=amounts,
    )


def oist_proof(requirements, page, proof):
    docs = []
    for k in (*DOCUMENTS, "photo", "enrollment", "english_score"):
        if k in requirements:
            docs.append(
                material(
                    "language" if k == "english_score" else k,
                    requirements[k],
                    "optional"
                    if k == "english_score"
                    else "conditional"
                    if k == "enrollment"
                    else "required",
                )
            )
    costs = []
    if "application_fee" in requirements:
        costs.append(
            money(
                "application_fee",
                "Application fee: JPY 5,000",
                currency="JPY",
                minimum=5000,
                maximum=5000,
                period="application",
            )
        )
    if docs or costs:
        proof["detail"] = detail(
            page, "Application Documents / Application Fee", materials=docs, money=costs
        )


def project_detail(row, facts, flags, materials, costs, funding):
    doc = row.evidence.get("detail")
    if doc:
        _project_doc(doc, "evidence.detail.", facts, flags, materials, costs, funding)
        if extra := doc.get("support"):
            _project_doc(extra, "evidence.detail.support.", facts, flags, materials, costs, funding)


def _project_doc(doc, prefix, facts, flags, materials, costs, funding):

    def add(field, value, path):
        facts.append(
            dict(
                field=field,
                value=value,
                locator=prefix + path,
                **{key: doc[key] for key in ("url", "observed", "expires")},
            )
        )

    for key, value in sorted(doc["facts"].items()):
        add(key, value, "facts." + key)
        if key == "language_waiver":
            flags.add("waiver")
        elif key == "funding" and value == "Fully funded":
            flags.update(["funded", "full"])
        elif key == "applicants":
            flags.add("individual")
    for i, item in enumerate(doc["materials"]):
        add(item["kind"], item["label"], f"materials.{i}.label")
        materials.append(item["label"] + " (" + item["status"] + ")")
    for i, item in enumerate(doc["money"]):
        add(item["kind"], item["label"], f"money.{i}.label")
        category = (
            costs
            if item["kind"]
            in {
                "fee",
                "application_fee",
                "registration_fee",
                "tuition",
                "accommodation",
                "insurance",
            }
            else funding
        )
        category.append(item["label"])
        if item["kind"] == "stipend":
            flags.update(["stipend", "funded"])


def check_registry(config):
    from crawler.summer import URLS

    review = config["programme_review"]
    if (
        review["reviewed_by"] != "OPin automated source review"
        or review["decision"] != "approved"
        or not review["rights"]
        or review["sources"][KAUST]["urls"] != [KAUST_GUIDE, KAUST_LIST]
        or config["feeds"][KAUST] != [KAUST_GUIDE, KAUST_GUIDE, 3]
    ):
        raise ValueError("Unreviewed programme endpoints")
    for source, urls in URLS.items():
        spec = review["sources"][source]
        if (
            spec["urls"] != list(urls)
            or config["feeds"][source] != [urls[0], urls[0], len(urls) + 1]
            or not spec["basis"]
            or not spec["scope"]
        ):
            raise ValueError("Unreviewed summer programme")
