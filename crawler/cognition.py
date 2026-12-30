"""Deterministic semantic projection. Links and clocks inherit from the same v1 record."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from crawler import campus, details, summer, sydney, tokyo
from crawler.eligibility import Rule, decide
from crawler.nexus import Record, fold, moment

__all__ = ["SemanticIndex", "current_facets", "decide", "describe", "project"]

# Labels are discovery facets only. Do not use them in an admissions decision.
DISCIPLINES = {
    "engineering": r"\bengineering\b|工程",
    "mechanical": (
        r"\b(mechanical|mechatronics|robotics|manufacturing|"
        r"propulsion)\b|机械|机器人"
    ),
    "materials": (
        r"\b(materials? science|metallurgy|metallurgical|"
        r"materials engineering|alloys?)\b|材料|冶金"
    ),
    "energy": (
        r"\b(energy|combustion|thermodynamics|power systems?|"
        r"propulsion|thermal engineering|marine energy)\b|能源|动力工程|热能工程"
    ),
    "electrical": r"\b(electrical|power electronics|electric power)\b|电气|电力",
    "electronics": (
        r"\b(electronics?|telecommunications|semiconductors?|"
        r"microelectronics)\b|电子|通信"
    ),
    "computer_science": (
        r"\b(comput(er|ing)|software|informatics|machine learning|"
        r"artificial intelligence|data science|cybersecurity)\b|计算机|人工智能|"
        r"软件"
    ),
    "mathematics": (
        r"\b(maths?|mathematics|mathematical|statistics|algebra|"
        r"geometry)\b|数学|统计学"
    ),
    "physics": r"\b(physics|astrophysics|quantum|photonics|astronomy)\b|物理|量子|天文",
    "chemistry": r"\b(chemistry|chemical|biochemistry)\b|化学",
    "ocean": (
        r"\b(naval architecture|offshore engineering|ocean(?:ographic)? engineering|"
        r"ship design|maritime technology|marine robotics|"
        r"maritime decarboni[sz]ation|marine energy|sustainable shipping|shipbuilding)\b|"
        r"船舶|海洋工程|海洋技术|造船|海洋能|航运脱碳"
    ),
    "marine": (
        r"\b(marine (engineering|propulsion|engines?)|ship (propulsion|machinery))\b|"
        r"轮机|船舶动力|船用机械"
    ),
    "environment": r"\b(environment(al)?|ecology|climate|sustainability)\b|环境|生态|气候",
    "economics": r"\b(economics?|econometrics|finance)\b|经济|金融",
    "management": r"\b(management|business administration)\b|管理",
    "humanities": (
        r"\b(history|humanities|literature|philosophy|linguistics)\b|人文|"
        r"文学|征文|诗歌"
    ),
    "social_science": (
        r"\b(sociology|social sciences?|anthropology|"
        r"political science)\b|社会科学|社会学"
    ),
    "arts": r"\b(arts?|fine arts|music|photography)\b|艺术|摄影|绘画",
    "interdisciplinary": (
        r"\b(interdisciplinary|multidisciplinary|cross-disciplinary)\b|"
        r"交叉学科|跨学科"
    ),
}
ENGINEERING = {"engineering", "mechanical", "electrical", "electronics", "marine", "ocean"}
TYPES = {
    "competition": r"\b(competition|contest)\b|竞赛|大赛|比赛",
    "scholarship": r"\bscholarships?\b|奖学金",
    "fellowship": r"\bfellowships?\b|研究员计划",
    "grant": r"\bgrants?\b|科研经费|资助项目",
    "internship": r"\b(internships?|interns?|co-op)\b|实习",
    "research_internship": r"\bresearch intern(ship)?s?\b|科研实习|科研见习",
    "summer_school": r"\bsummer school\b|暑期学校",
    "exchange": r"\bexchange (programme?|students?)\b|交换生|交流项目",
    "conference": r"\b(conference|symposium)\b|学术会议",
    "call_for_papers": r"\b(call for papers|cfp)\b|征稿|征文",
    "hackathon": r"\bhackathons?\b|黑客松",
    "open_source": r"\bopen[ _-]source\b|开源",
    "award": r"\bawards?\b|奖项|奖评选",
    "training": r"\btraining programme?s?\b|培训项目",
    "volunteer_research": r"\b(volunteer research|research volunteers?)\b|科研志愿者",
}
PATTERNS = {k: re.compile(v, re.I) for k, v in (DISCIPLINES | TYPES).items()}
MATERIALS = {
    "cv": r"\b(cv|résumé|resume)\b|简历",
    "transcript": r"\btranscripts?\b|成绩单",
    "references": r"letters? of recommendation|reference letters?|推荐信",
    "statement": r"personal statement|statement of purpose|个人陈述",
    "proposal": r"research proposal|研究计划",
    "portfolio": r"portfolio|作品集",
    "enrollment": r"proof of enrol[l]?ment|在读证明",
    "language": r"language certificate|语言成绩",
    "id": r"proof of identity|身份证明",
    "nomination": r"nomination letter|提名信",
}
MONEY = {
    "application_fee": "Application fee",
    "registration_fee": "Registration fee",
    "tuition": "Tuition",
    "accommodation": "Accommodation",
    "insurance": "Insurance",
    "stipend": "Stipend",
    "travel": "Travel allowance",
    "scholarship": "Scholarship",
    "grant": "Research grant",
    "prize_pool": "Total prize pool",
    "award": "Individual prize",
    "funding_cap": "Funding cap",
    "reimbursement": "Reimbursement",
    "loan": "Loan",
    "budget": "Project budget",
    "funding": "Funding",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fact(Strict):
    field: str
    value: str
    locator: str
    url: str | None = None
    observed: str | None = None
    expires: str | None = None


class Event(Strict):
    event: str
    value: str


class Semantic(Strict):
    types: list[str]
    disciplines: list[str]
    flags: list[str]
    excluded: list[str]
    materials: list[str]
    costs: list[str]
    funding: list[str]
    modes: list[str]
    dates: list[Event]
    facts: list[Fact]
    required: Rule | None
    preferences: list[Rule]


class SemanticIndex(Strict):
    version: Literal[1]
    generated: str
    items: dict[str, Semantic]


def group(op, *args):
    return dict(op=op, args=list(args))


def conditions(row, flags, excluded):
    """Only compile scoped clauses whose evidence has been retained. Preserve other text."""
    proof = row.evidence
    note = proof.get("eligibility", "")
    source = row.source
    extra = proof.get("requirements", {})
    field = proof.get("fields", {}).get("eligibility", {})
    observation = field.get("observed_at") if isinstance(field, dict) else ""
    if (
        isinstance(field, dict)
        and field
        and (
            field.get("state") != "observed"
            or field.get("method") == "carry_forward"
            or field.get("conflict")
        )
    ):
        return None
    guides = proof.get("guides", {})
    if source in campus.URLS and proof.get("detail"):
        return campus.conditions(row, flags, excluded)
    if source == sydney.SOURCE and proof.get("detail"):
        return sydney.conditions(row, flags)
    if source == tokyo.SOURCE and proof.get("detail"):
        return tokyo.conditions(row, flags)
    if source in summer.URLS and proof.get("detail"):
        return summer.conditions(row, flags)
    if source == details.KAUST and proof.get("detail"):
        return details.kaust_conditions(row, flags)
    if source == "ukri" and proof.get("fields", {}).get("signals"):
        return details.ukri_conditions(row)
    if not note and not extra and not guides:
        return None
    clock = {}
    if observation:
        clock["observed"] = observation
    if source == "erasmus-mundus":
        guide = proof.get("guidance", {})
        if not guide.get("observed") or not row.rules.get("degree", {}).get("expires"):
            return None
        clock.update(observed=guide["observed"], expires=row.rules["degree"]["expires"])

    def has(key, *values, evidence=note):
        return dict(op="in", field=key, values=list(values), evidence=evidence, **clock)

    def review(key, evidence=note):
        return dict(op="unknown", field=key, evidence=evidence, **clock)

    if source == "erasmus-mundus" and all(
        w in note
        for w in ("have a bachelor", "last year", "graduate before", "officially recognised")
    ):
        flags.update(["bachelor", "individual"])
        degree = has("degree", "bachelor", "本科")
        return group(
            "any",
            group("all", degree, has("enrollment", "graduate")),
            group(
                "all", degree, has("enrollment", "final_year"), has("graduate_before_start", "yes")
            ),
            has("equivalent", "yes"),
        )
    if source == "oist" and all(
        w in note
        for w in ("last two years", "any year of a master's", "graduated with", "final two years")
    ):
        flags.update(["individual", "bachelor", "master"])
        if "Japan or overseas" in note:
            flags.add("international")
        paths = group(
            "any",
            group(
                "all",
                has("degree", "master", "硕士"),
                has("enrollment", "enrolled", "graduate", "final_year"),
            ),
            group(
                "all",
                has("degree", "bachelor", "本科"),
                group(
                    "any",
                    has("enrollment", "graduate", "final_year"),
                    has("final_two_years", "yes"),
                ),
            ),
        )
        rules = [paths]
        if "phd_excluded" in extra:
            rules.append(group("not", has("degree", "phd", "博士", evidence=extra["phd_excluded"])))
        if "home_approval" in extra:
            reason = extra["home_approval"]
            rules.append(
                group(
                    "if",
                    has("enrollment", "enrolled", "final_year", evidence=reason),
                    has("approval", "yes", evidence=reason),
                )
            )
        if "discipline" in extra:
            rules.append(review("discipline", extra["discipline"]))
        return group("all", *rules)
    if source == "simpler-grants" and "nsf-sstem" in guides:
        terms = guides["nsf-sstem"]
        evidence = terms["facts"]
        if "institution" in evidence:
            clock.update(observed=terms["observed"], expires=terms["expires"])
            excluded.add("individual")
            clauses = [has("applicant", "university", evidence=evidence["institution"])]
            if "country" in evidence:
                clauses += [
                    has("institution_country", "us", "美国", evidence=evidence["country"]),
                    review("institution_type", evidence["country"]),
                ]
            else:
                clauses.append(review("institution_type", evidence["institution"]))
            return group("all", *clauses)
    if source == "nlnet" and ("open_license" in extra or guides):
        rules = []
        if "open_license" in extra:
            rules.append(has("open_license", "yes", evidence=extra["open_license"]))
        for terms in guides.values():
            evidence = terms["facts"]
            clock.update(observed=terms["observed"], expires=terms["expires"])
            if "applicants" in evidence:
                flags.add("individual")
                rules.append(
                    has(
                        "applicant",
                        "individual",
                        "university",
                        "company",
                        "nonprofit",
                        "government",
                        "research_institution",
                        evidence=evidence["applicants"],
                    )
                )
                rules.append(
                    review("open_license", evidence.get("license_scope", evidence["applicants"]))
                )
            if "maintenance" in evidence:
                rules.append(has("maintenance_only", "no", evidence=evidence["maintenance"]))
                if "applicants" not in guides.get("nlnet-guide", {}).get("facts", {}):
                    rules.append(review("maintenance_only", evidence["maintenance"]))
        clock.clear()
        if not rules:
            return None
        if "eu_scope" in extra:
            rules.append(review("location", extra["eu_scope"]))
        return group("all", *rules)
    if source == "cern" and "Full-time enrolment throughout" in note:
        flags.add("individual")
        clauses = [
            has("enrollment", "enrolled", "final_year"),
            has("full_time", "yes"),
            review("discipline", note.split(".")[0]),
        ]
        if "no phd" in note.lower():
            clauses.append(group("not", has("degree", "phd", "博士")))
        if "bachelor’s or master’s" in note.lower():
            flags.update(["bachelor", "master"])
        if (
            "Currently excluded (Pakistani, Lithuanian, Latvian, Cypriot, Croatian and Turkish"
            in note
        ):
            clauses += [
                group("not", has("nationality", "pk", "lt", "lv", "cy", "hr", "tr")),
                review("nationality"),
            ]
        if "semesters" in note:
            clauses.append(review("semesters"))
        if "Good English" in note:
            clauses.append(review("language"))
        return group("all", *clauses)
    if (
        source == "cie"
        and re.search(r"关于提名20\d\d年度会士候选人", row.title)
        and "高级会员满三年" in note
        and "两院院士可免" in note
    ):
        return group(
            "all",
            has("nomination", "yes", evidence=row.title),
            group(
                "waiver",
                dict(op="range", field="membership_years", min=3, evidence=note, **clock),
                has("academician", "yes"),
            ),
            review("applicant"),
        )
    if source == "cie" and "国内高校、科研机构或骨干企业" in note:
        excluded.add("individual")
        return group(
            "all",
            has("applicant", "university", "research_institution", "company"),
            has("institution_country", "cn", "中国"),
            review("institution_type"),
        )
    if source == "chinawriter" and "全国各高校全日制在校学生" in note:
        flags.add("individual")
        return group(
            "all",
            has("enrollment", "enrolled", "final_year"),
            has("full_time", "yes"),
            has("study_country", "cn", "中国"),
        )
    if source == "chinawriter" and "不限年龄" in note:
        return group(
            "all", dict(op="unrestricted", field="age", evidence=note, **clock), review("applicant")
        )
    if proof.get("applicant_restriction"):
        return review("applicant", proof["applicant_restriction"])
    return review("applicant") if note else None


def describe(row: Record):
    """Project one record. A locator is relative to index.items[id], never a join on title."""
    data = row.evidence.get("fields", {})
    extra = row.evidence.get("requirements", {})
    facts, dates, costs, funding, materials = [], [], [], [], []
    flags, excluded, modes = set(), set(), set()
    types, disciplines = set(), set()

    def fact(field, value, locator):
        item = dict(field=field, value=value, locator=locator)
        if field == "eligibility":
            guide = row.evidence.get("guidance")
            if guide:
                item.update(
                    url=guide["url"],
                    observed=guide["observed"],
                    expires=row.rules["degree"]["expires"],
                )
            elif doc := row.evidence.get("detail"):
                item.update({key: doc[key] for key in ("url", "observed", "expires")})
            elif isinstance(data.get("eligibility"), dict):
                item.update(observed=data["eligibility"].get("observed_at"))
        if field == "fee" and (doc := row.evidence.get("detail")):
            item.update({key: doc[key] for key in ("url", "observed", "expires")})
        facts.append(item)

    def event(name, value, path):
        if value:
            dates.append(dict(event=name, value=value))
            fact(name, value, path)

    if row.kind in TYPES:
        types.add(row.kind)
    if row.kind.endswith(" grant"):
        types.add("grant")
    if "open_source" in row.kind:
        types.add("open_source")
    if row.kind == "research internship":
        types.update(["research_internship", "internship"])
    for t in sorted(types):
        fact("type", t, "kind")
    if row.source == "ccfddl" and row.field in {
        "AI",
        "DS",
        "SE",
        "SC",
        "CG",
        "DB",
        "NW",
        "MX",
        "HI",
        "CT",
    }:
        disciplines.add("computer_science")
        fact("discipline", "computer_science", "field")
    for key in ("title", "program", "field"):
        text = getattr(row, key)
        if key == "program" and row.source != "ukri":
            continue
        for label, pattern in PATTERNS.items():
            group = disciplines if label in DISCIPLINES else types
            if label not in group and pattern.search(text):
                if label in {"competition", "scholarship"} and row.kind == "grant":
                    continue
                group.add(label)
                fact("discipline" if label in DISCIPLINES else "type", label, key)
    if disciplines & ENGINEERING:
        flags.add("engineering")
    if disciplines & {"ocean", "marine"}:
        flags.add("marine")
    if "open_source" in types:
        flags.add("open_source")
    if re.search(r"\bsummer\b|暑期|暑假", row.title, re.I):
        flags.add("summer")
        fact("season", "summer", "title")
    for key, pattern in {
        "remote": r"\bremote\b|远程",
        "online": r"\b(online|virtual)\b|线上",
        "onsite": r"\bon[- ]?site\b|线下",
        "hybrid": r"\bhybrid\b|混合",
    }.items():
        if re.search(pattern, row.location, re.I):
            modes.add(key)
            fact("mode", key, "location")
    if "remote" in modes:
        flags.add("remote")
    event("opens", row.opens, "opens")
    event("deadline", row.deadline, "deadline")
    if row.source == "simpler-grants" and data.get("posted"):
        event(
            "published",
            datetime.strptime(data["posted"], "%b %d, %Y").date().isoformat(),
            "evidence.fields.posted",
        )
    if row.source == "ccfddl":
        for j, stamp in enumerate(data.get("deadlines", [])):
            if isinstance(stamp, str) and re.match(r"^\d{4}-\d\d-\d\d ", stamp):
                event("round", stamp[:10], f"evidence.fields.deadlines.{j}")
    if row.source == "oist":
        m = re.search(r"Between (\w+ \d+, \d{4}) - (\w+ \d+, \d{4})$", data.get("line", ""))
        if m:
            for name, stamp in zip(("project_start", "project_end"), m.groups(), strict=True):
                event(
                    name,
                    datetime.strptime(stamp, "%B %d, %Y").date().isoformat(),
                    "evidence.fields.line",
                )
    for key in (
        "invited_deadline",
        "nomination_deadline",
        "materials_deadline",
        "interview",
        "results",
        "project_start",
        "project_end",
        "duration",
        "rolling",
    ):
        if extra.get(key):
            event(key, extra[key], "evidence.requirements." + key)
    fee = row.rules.get("fee", {})
    if fee.get("evidence") and fee.get("allow") in (["free"], ["paid"]):
        value = fee["allow"][0]
        if value == "free":
            flags.add("free")
        else:
            excluded.add("free")
        if "application_fee" not in extra and not row.evidence.get("detail"):
            costs.append("Entry fee: " + value)
        fact("fee", value, "rules.fee.evidence")
    if row.source == "ukri" and row.program == "Loan":
        funding.append("Loan")
        fact("loan", "Loan", "program")
    if row.source == "ukri" and row.program == "Fellowship, Grant":
        funding.extend(["Fellowship", "Grant"])
        flags.add("funded")
        fact("funding", row.program, "program")
    if row.rules.get("funding", {}).get("evidence") and not extra.get("funding"):
        funding.append(row.rules["funding"]["evidence"])
        fact("funding", funding[-1], "rules.funding.evidence")
        if "funded" in row.rules["funding"].get("allow", []):
            flags.add("funded")
    for key, guide in sorted(row.evidence.get("guides", {}).items()):
        for field, value in sorted(guide["facts"].items()):
            fact(field, value, f"evidence.guides.{key}.facts.{field}")
            facts[-1].update(url=guide["url"], observed=guide["observed"], expires=guide["expires"])
            if field in {"stipend", "travel", "housing_support"}:
                funding.append(MONEY.get(field, "Housing") + ": " + value)
                flags.add("funded")
                if field == "stipend":
                    flags.add("stipend")
            if field == "applicants":
                funding.append(value)
                flags.add("funded")
    for key, value in sorted(extra.items()):
        if not isinstance(value, str) or not value:
            continue
        path = "evidence.requirements." + key
        if (
            row.source == "oist"
            and row.evidence.get("detail")
            and key in {*MATERIALS, "photo", "english_score", "application_fee"}
        ):
            continue
        if key in MONEY:
            dest = (
                costs
                if key
                in {"application_fee", "registration_fee", "tuition", "insurance", "accommodation"}
                else funding
            )
            dest.append(MONEY[key] + ": " + value)
            if key == "stipend":
                flags.add("stipend")
            if key in {"grant", "scholarship", "stipend", "funding"}:
                flags.add("funded")
            if key == "funding" and fold(value) == "fully funded":
                flags.add("full")
        if key in MATERIALS or key == "photo":
            materials.append(value)
        if key == "language_waiver":
            flags.add("waiver")
        fact(key, value, path)
    details.project_detail(row, facts, flags, materials, costs, funding)
    required = conditions(row, flags, excluded)
    # The student is the applicant. A later supervisor nomination is a separate step.
    individual_calls = {sydney.SOURCE, tokyo.SOURCE, summer.WHOI, details.KAUST}
    detail = row.evidence.get("detail", {})
    if (
        required
        and row.source in individual_calls
        and (applicants := detail.get("facts", {}).get("applicants"))
    ):
        required["args"].append(
            dict(
                op="in",
                field="applicant",
                values=["individual", "个人"],
                evidence=applicants,
                observed=detail["observed"],
                expires=detail["expires"],
            )
        )
    if required:
        fact(
            "eligibility",
            "conditions",
            "evidence.eligibility"
            if row.evidence.get("eligibility")
            else "evidence.guides"
            if row.evidence.get("guides")
            else "evidence.requirements",
        )
    preferences = []
    if row.source == sydney.SOURCE and row.location == "Sydney, Australia":
        # Target country is a search preference, not citizenship or a residency restriction.
        preferences.append(
            dict(
                op="in",
                field="target_country",
                values=["AU", "Australia", "澳大利亚"],
                evidence=row.location,
            )
        )
    for field in ("fee", "funding", "location"):
        rule = row.rules.get(field, {})
        if rule.get("allow") and rule.get("evidence"):
            preferences.append(
                dict(op="in", field=field, values=rule["allow"], evidence=rule["evidence"])
            )
    return dict(
        types=sorted(types or {"other"}),
        disciplines=sorted(disciplines),
        flags=sorted(flags),
        excluded=sorted(excluded),
        materials=materials,
        costs=costs,
        funding=funding,
        modes=sorted(modes),
        dates=dates,
        facts=facts,
        required=required,
        preferences=preferences,
    )


BACKING_FIELDS = {
    "individual": {"applicants", "institution"},
    "bachelor": {"eligibility"},
    "master": {"eligibility"},
    "international": {"eligibility"},
    "mainland": {"eligibility"},
    "free": {"fee"},
    "waiver": {"language_waiver"},
    "funded": {
        "stipend",
        "travel",
        "housing_support",
        "applicants",
        "grant",
        "scholarship",
        "funding",
    },
    "full": {"funding"},
    "stipend": {"stipend"},
}


def current_facets(row, semantic, now):
    """Match the browser. A newer notice cannot renew a different document."""
    if (
        row.conflicts
        or row.status == "unavailable"
        or not row.observed
        or not row.expires
        or not moment(row.observed) <= now < moment(row.expires)
    ):
        return set(), set()

    def supported(tag):
        if tag not in BACKING_FIELDS:
            return True
        facts = semantic["facts"]
        proof = [f for f in facts if f["field"] in BACKING_FIELDS[tag]]
        if tag == "individual" and not proof:
            proof = [f for f in facts if f["field"] == "eligibility"]
        return any(
            (not f.get("observed") or moment(f["observed"]) <= now)
            and (not f.get("expires") or now < moment(f["expires"]))
            and (tag != "full" or fold(f["value"]) == "fully funded")
            and (
                f["field"] not in {"travel", "housing_support"}
                or f["locator"].startswith("evidence.guides.")
            )
            for f in proof
        )

    return {t for t in semantic["flags"] if supported(t)}, {
        t for t in semantic["excluded"] if supported(t)
    }


def project(index):
    payload = dict(
        version=1, generated=index.generated, items={r.id: describe(r) for r in index.items}
    )
    SemanticIndex.model_validate(payload)
    return payload
