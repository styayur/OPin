"""Independent source-witness census over an exported v1 snapshot.

No imports from the producer or its eligibility engine. The reference uses
source-specific evidence before inspecting the client's executable predicates.
"""

import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from urllib.parse import urlsplit


def instant(value):
    result = datetime.fromisoformat(value)
    if not result.tzinfo:
        raise ValueError("Missing observation offset")
    return result


def current(proof, when):
    return bool(
        proof.get("observed")
        and proof.get("expires")
        and instant(proof["observed"]) <= when < instant(proof["expires"])
    )


def boundary(value, *, start):
    if len(value) != 10:
        return instant(value)
    # A civil date has passed everywhere only once UTC-12 has reached tomorrow.
    midnight = datetime.combine(date.fromisoformat(value), time.min, UTC)
    return midnight + timedelta(hours=36 if start else -14)


def opened(r, when):
    proof = r["evidence"]
    if not (
        r["official"]
        and r["status"] == "open"
        and not r.get("conflicts")
        and str(proof.get("declaration") or "").strip()
        and current(r, when)
    ):
        return False
    if r.get("opens") and boundary(r["opens"], start=True) > instant(r["observed"]):
        return False
    if r.get("deadline") and when >= boundary(r["deadline"], start=False):
        return False
    fields = proof.get("fields", {})
    if r["source"] == "sydney-engineering":
        return (
            fields.get("window") == "ongoing"
            and {"portal", "eligibility"} <= set(fields.get("terms", []))
            and bool(proof.get("detail", {}).get("facts", {}).get("rolling"))
        )
    if r["source"] == "simpler-grants":
        return fields.get("status") == "Open" and r[
            "url"
        ] == "https://simpler.grants.gov" + fields.get("path", "")
    if r["source"] == "ukri":
        ids = fields.get("fields", {})
        return (
            fields.get("url") == r["url"]
            and ids.get("Opportunity status") == "Open"
            and not fields.get("signals", {}).get("suspended")
            and bool(r.get("deadline") or ids.get("Closing date") == "Open - no closing date")
        )
    if r["source"] == "kaust-vsrp":
        return (
            fields.get("url") == r["url"]
            and fields.get("suspended") is False
            and bool(proof.get("detail", {}).get("facts", {}).get("rolling"))
        )
    return True


def receipt(proof, host):
    return bool(
        re.fullmatch(r"[0-9a-f]{64}", proof.get("sha256") or "")
        and urlsplit(proof.get("url", "")).hostname == host
        and proof["url"].startswith("https://")
    )


def witnesses(r, when):
    """Fields with an independently interpretable obligation in retained evidence."""
    source = r["source"]
    proof = r["evidence"]
    fields = proof.get("fields", {})
    detail = proof.get("detail", {})
    text = proof.get("eligibility", "")
    if detail and not current(detail, when):
        return set()
    if (
        source == "sydney-engineering"
        and receipt(proof, "www.sydney.edu.au")
        and receipt(detail, "www.sydney.edu.au")
        and r["url"] == proof["url"]
        and "phd" in text.casefold()
        and detail.get("facts", {})
        .get("apply_url", "")
        .startswith("https://sydneyuniversity.formstack.com/forms/")
    ):
        return {"target_degree"}
    if source == "ukri" and receipt(proof, "www.ukri.org"):
        signals = fields.get("signals", {})
        supported = set()
        if (
            "must be based at a uk research organisation" in signals.get("institution", "").lower()
            and signals["institution"] in text
        ):
            supported.add("institution_country")
        if "invit" in signals.get("invited", "").lower() and signals["invited"] in text:
            supported.add("invited")
        return supported
    if (
        source == "kaust-vsrp"
        and receipt(proof, "admissions.kaust.edu.sa")
        and receipt(detail, "admissions.kaust.edu.sa")
        and detail["url"].endswith("/study/internships")
        and "year 3" in text
        and "PhD" in text
    ):
        return {"study_year", "degree"}
    if (
        source == "whoi-ssf"
        and receipt(proof, "www.whoi.edu")
        and receipt(detail, "www.whoi.edu")
        and "undergraduate" in text.lower()
        and "graduat" in text.lower()
    ):
        return {"degree", "graduate_before_start"}
    if (
        source == "utokyo-amgen"
        and receipt(proof, "www.u-tokyo.ac.jp")
        and {"level", "year", "return"} <= set(fields.get("checks", []))
        and "undergraduate" in text.lower()
    ):
        return {"degree", "graduate_before_start"}
    if (
        source == "nlnet"
        and receipt(proof, "nlnet.nl")
        and proof.get("requirements", {}).get("open_license")
        and fields.get("call", {}).get("invitation")
    ):
        return {"open_license"}
    if source == "simpler-grants":
        guide = proof.get("guides", {}).get("nsf-sstem", {})
        if (
            receipt(proof, "simpler.grants.gov")
            and receipt(guide, "www.nsf.gov")
            and fields.get("number") == "25-514"
            and "higher education institutions" in guide.get("facts", {}).get("institution", "")
            and current(guide, when)
        ):
            return {"applicant"}
    field = fields.get("eligibility", {})
    if (
        isinstance(field, dict)
        and field.get("state") == "observed"
        and not field.get("conflict")
        and field.get("method") != "carry_forward"
    ):
        if source == "cern" and "Full-time enrolment throughout" in text:
            return {"enrollment", "full_time"}
        if source == "chinawriter" and "全日制在校学生" in text:
            return {"full_time", "enrollment"}
        if source == "cie" and "高级会员满三年" in text:
            return {"membership_years"}
        if source == "cie" and "国内高校、科研机构或骨干企业" in text:
            return {"applicant", "institution_country"}
    return set()


def matches_limit(rule, source):
    """Verify one *meaningful* predicate, including the bound or permitted values."""
    key = rule["field"]
    if key in {"study_year", "membership_years"}:
        return rule["op"] == "range" and rule.get("min") == 3 and rule.get("max") is None
    if rule["op"] != "in":
        return False
    values = {v.strip().casefold() for v in rule.get("values", [])}
    if not values:
        return False
    if key == "institution_country":
        return values <= (
            {"uk", "gb", "united kingdom", "英国"} if source == "ukri" else {"cn", "中国"}
        )
    if key == "applicant":
        if source == "simpler-grants":
            return values == {"university"}
        return values == {"university", "research_institution", "company"}
    if key == "target_degree":
        if not values & {"phd", "博士"}:
            return False
        allowed = {"phd", "博士"}
        if "master" in rule["evidence"].casefold():
            allowed.update({"master", "硕士", "research_master", "master_by_research"})
        return values <= allowed
    if key == "degree":
        return values <= {"bachelor", "本科"} or (
            source == "kaust-vsrp" and values <= {"master", "硕士"}
        )
    if key == "enrollment":
        return values == {"enrolled", "final_year"}
    if key == "graduate_before_start":
        return values == {"no"}
    return key in {"open_license", "invited", "full_time"} and values == {"yes"}


def match_clause(rule, approved, when, source):
    """Require an evidenced, live and restrictive predicate in an obligation position."""
    if not rule or rule.get("conflict"):
        return False
    op = rule.get("op")
    if op == "if":
        children = rule.get("args", [])
        return len(children) == 2 and match_clause(children[1], approved, when, source)
    if op in {"any", "all", "waiver"}:
        return any(match_clause(x, approved, when, source) for x in rule.get("args", []))
    if not (rule.get("field") in approved and (rule.get("evidence") or "").strip()):
        return False
    if rule.get("observed") and when < instant(rule["observed"]):
        return False
    if rule.get("expires") and when >= instant(rule["expires"]):
        return False
    return matches_limit(rule, source)


def census(index, semantics):
    """Check one opportunity per consolidated ID and compare the exact ID sets."""
    stamp = index["generated"]
    when = instant(stamp)
    records = index["items"]
    sem = semantics["items"]
    keys = {r["id"] for r in records}
    if len(keys) != len(records) or keys != sem.keys() or stamp != semantics["generated"]:
        raise ValueError("Independent audit requires one matching snapshot")
    totals = defaultdict(Counter)
    ids = []
    verified = []
    blocked = []
    duplicates = []
    seen = set()
    for r in records:
        key = r["id"]
        totals[r["source"]]["total"] += 1
        if not opened(r, when):
            continue
        verified.append(key)
        totals[r["source"]]["verified"] += 1
        supported = witnesses(r, when)
        if not supported:
            continue
        totals[r["source"]]["supported"] += 1
        if not match_clause(sem[key].get("required"), supported, when, r["source"]):
            blocked.append(key)
            continue
        signature = (r["url"], r.get("edition", ""))
        if signature in seen:
            duplicates.append(key)
            continue
        seen.add(signature)
        totals[r["source"]]["actionable"] += 1
        ids.append(key)
    return dict(
        at=stamp,
        total=len(records),
        verified=len(verified),
        actionable=len(ids),
        by_source=dict(sorted(totals.items())),
        verified_ids=sorted(verified),
        actionable_ids=sorted(ids),
        supported_without_rule=sorted(blocked),
        duplicate_urls=sorted(duplicates),
        ids_sha256=sha256("\n".join(sorted(ids)).encode()).hexdigest(),
    )
