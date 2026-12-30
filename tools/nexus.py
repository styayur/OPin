"""Derive a versioned read model from the checked v1 snapshot and direct observations."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from crawler import __version__, campus, details, summer, sydney, tokyo
from crawler import health as source_health
from crawler.actionability import grouped
from crawler.availability import cutoff_field
from crawler.cognition import SemanticIndex, project
from crawler.config import SOURCES_DIR
from crawler.contract import DatasetV1
from crawler.distribution import population
from crawler.nexus import TERMS, Index, Record, classify, fold, moment
from crawler.programmes import GUIDES, attach, mozilla, verified_facts
from crawler.publish import _fold, _wrap, write_atomic
from crawler.security.urls import normalize_url, parse_url
from crawler.site import match_rule
from crawler.sources import load_registry
from tools.intake import FACTS, PAGE_SIZE, PROJECT, registry, requests_for

ATTRIBUTION = [
    "OPin • https://github.com/styayur/OPin • software AGPL-3.0-only. Source rights preserved.",
    "Mozilla Foundation • 2027 Call for Applications • CC BY 4.0 unless indicated. "
    "First-round dates and independent track figures normalised. "
    "https://www.mozillafoundation.org/en/meet-mozilla/website-licensing/",
    "CCFDDL © 2021 CCFDDL • MIT • https://github.com/ccfddl/ccf-deadlines/blob/main/LICENSE",
    "UKRI • Funding finder • https://www.ukri.org/opportunity/ • "
    "UKRI content CC BY-NC-SA 4.0 except where otherwise stated. Dates normalised by OPin.",
    (Path(__file__).resolve().parents[1] / "docs/ccfddl-license.md").read_text(encoding="utf8"),
    "Simpler.Grants.gov • https://simpler.grants.gov/search • selected public metadata. "
    "This product is not endorsed or certified by the U.S. Department of Health "
    "and Human Services.",
    "Erasmus Mundus Catalogue and programme guidance • European Union, EACEA, "
    "https://www.eacea.ec.europa.eu/scholarships/erasmus-mundus-catalogue_en • selected metadata "
    "and normalised rules. EU-owned content CC BY 4.0 except where otherwise indicated "
    "https://creativecommons.org/licenses/by/4.0/.",
]
CLOSED = {"expired", "closed", "ended", "withdrawn", "cancelled"}


def valid_posting(source, job, url):
    provider, org = source.split("-", 1)
    if provider == "lever":
        return bool(
            re.fullmatch("[0-9a-f-]{36}", job) and url == f"https://jobs.lever.co/{org}/{job}"
        )
    if provider != "board" or not re.fullmatch("[0-9]{1,15}", job):
        return False
    direct = {
        "databricks": f"https://databricks.com/company/careers/open-positions/job?gh_jid={job}",
        "duolingo": f"https://careers.duolingo.com/jobs/{job}?gh_jid={job}",
        "pinterest": f"https://www.pinterestcareers.com/jobs/?gh_jid={job}",
        "stripe": f"https://stripe.com/jobs/search?gh_jid={job}",
    }
    return url in {
        f"https://boards.greenhouse.io/{org}/jobs/{job}",
        f"https://boards.greenhouse.io/{org}/jobs/{job}?gh_jid={job}",
        f"https://job-boards.greenhouse.io/{org}/jobs/{job}",
        f"https://job-boards.greenhouse.io/{org}/jobs/{job}?gh_jid={job}",
        f"https://job-boards.eu.greenhouse.io/{org}/jobs/{job}",
    } or (org in direct and url == direct[org])


def uid(key, value):
    return key.lower() + "-" + hashlib.sha256(value.encode()).hexdigest()[:16]


def uk_date(value):
    if value in ("N/A", "Open - no closing date", "To be confirmed"):
        return ""
    for fmt in ("%d %B %Y %I:%M%p UK time", "%d %B %Y"):
        try:
            dt = datetime.strptime(value, fmt)
        except ValueError:
            continue
        if fmt.endswith("%Y"):
            return dt.date().isoformat()
        return dt.replace(tzinfo=ZoneInfo("Europe/London")).isoformat()
    raise ValueError("Unexpected UK time")


def legacy_records(payload):
    data = DatasetV1.model_validate(payload)
    for o in data.items:
        q = data.quality[o.id].availability
        field = cutoff_field(o)
        end = getattr(o, field)
        proofs = o.verification.field_evidence

        def known(name, proofs=proofs):
            p = proofs.get(name)
            return (
                p
                and p.state == "observed"
                and not p.conflict
                and p.method != "carry_forward"
                and p.excerpt
            )

        rules = {}
        fee = proofs.get("entry_fee")
        # Public category, fee and prize proofs retain metadata without publisher prose.
        if (
            fee
            and fee.state == "observed"
            and not fee.conflict
            and fee.method != "carry_forward"
            and fee.source_url
            and fee.observed_at
            and o.entry_fee.status in ("free", "paid")
        ):
            rules["fee"] = {
                "allow": [o.entry_fee.status],
                "exclusive": True,
                "evidence": f"entry_fee.status = {o.entry_fee.status}",
            }
        if known("eligibility") and "不限年龄" in o.eligibility.note:
            rules["age"] = {"min": 0, "evidence": known("eligibility")}
        if rule := match_rule(o):
            note = o.eligibility.note
            expiry = min(moment(rule["expires"]), moment(rule["until"])).isoformat()
            rules["discipline"] = {"evidence": note.split(".")[0]}
            for dim, phrase, extra in [
                ("degree", "No PhD", {"deny": ["phd", "博士"]}),
                (
                    "nationality",
                    "Pakistani, Lithuanian, Latvian, Cypriot, Croatian and Turkish",
                    {"deny": ["pk", "lt", "lv", "cy", "hr", "tr"]},
                ),
                (
                    "language",
                    "Good English or French",
                    {"allow": ["en", "fr", "english", "french", "英语", "法语"]},
                ),
            ]:
                if phrase in note:
                    rules[dim] = {**extra, "evidence": note, "expires": expiry}
        basis = q.basis
        info = {
            "fields": {k: v.model_dump(mode="json", exclude_none=True) for k, v in proofs.items()},
            "sha256": o.source.content_hash,
            "basis": basis,
        }
        if q.verified_open:
            info["declaration"] = q.declaration.text
        if o.eligibility.note:
            info["eligibility"] = o.eligibility.note
        yield Record(
            id=o.id,
            source=o.source.source_id,
            title=o.title,
            url=o.source.canonical_url,
            kind=" ".join(o.categories) or "other",
            organizer=", ".join(x.name for x in o.organizers),
            evidence=info,
            rules=rules,
            observed=o.verification.reviewed_at.isoformat() if o.verification.reviewed_at else "",
            expires=q.refresh_due_at.isoformat() if q.refresh_due_at else "",
            opens=o.registration_opens_at.isoformat()
            if o.registration_opens_at and known("registration_opens_at")
            else "",
            deadline=end.isoformat() if end and known(field) else "",
            official=o.source.type in {"organizer_official", "institution_official"},
            status="closed"
            if basis in CLOSED
            else "open"
            if q.verified_open
            else basis
            if basis in {"upcoming", "unavailable"}
            else "unknown",
            conflicts=[k for k, p in proofs.items() if p.conflict],
            alternatives=[{"source": s.source_id, "url": s.canonical_url} for s in o.alternates],
        )


def from_row(key, raw, page, now):
    observed = moment(page["observed"])
    proof = {"url": page["url"], "sha256": page["sha256"], "fields": raw}
    common = dict(
        source=key,
        observed=observed.isoformat(),
        evidence=proof,
        expires=(observed + timedelta(hours=36)).isoformat(),
        official=key == "ukri",
    )
    if key in campus.URLS:
        return campus.record(key, page)
    if key == sydney.SOURCE:
        return sydney.record(page)
    if key == summer.HKU:
        return summer.hku_record(page)
    if key == "mozilla-2027":
        return mozilla(raw, page, common)
    if key == "ccfddl":
        dates = sorted(
            {
                date.fromisoformat(v[:10])
                for v in raw["deadlines"]
                if isinstance(v, str) and re.match(r"^\d{4}-\d\d-\d\d ", v)
            }
        )
        ends = next((d for d in dates if d >= now.date()), max(dates, default=None))
        edition = str(raw["year"])
        return Record(
            **common,
            id=uid(key, raw["edition"]),
            title=f"{raw['title']} {edition} · {raw['name']}",
            url="https://ccfddl.com/",
            kind="conference",
            location=raw["place"] or "",
            field=raw["field"] or "",
            series=raw["title"] + " · " + raw["name"],
            edition=edition,
            deadline=str(ends or ""),
            status="closed" if not dates and int(edition) < now.year else "unknown",
        )
    if key in ("oist", "nlnet"):
        line = raw["line"]
        rules = {}
        requirements = raw.get("requirements", {})
        if requirements:
            if any(FACTS[key][field][1] != fact for field, fact in requirements.items()):
                raise ValueError("Unrecognized fact")
            proof["requirements"] = requirements
        if key == "oist":
            m = re.match(
                r"((?:Spring|Fall) 20\d\d Internship) (\w+ \d+, 20\d\d, \d\d:\d\d) \(JST UTC\+9\)",
                line,
            )
            if not m:
                return None
            end = datetime.strptime(m[2], "%B %d, %Y, %H:%M").replace(tzinfo=ZoneInfo("Asia/Tokyo"))
            name = "OIST Research " + m[1]
            details.oist_proof(requirements, page, proof)
            evidence = next(
                (
                    r["line"]
                    for r in page["rows"]
                    if r["line"].startswith("Those who are currently enrolled")
                ),
                "",
            )
            if "last two years" in evidence and "any year of a master's degree" in evidence:
                proof["eligibility"] = evidence
                rules["degree"] = {"allow": ["master", "硕士"], "evidence": evidence}
            if "phd_excluded" in requirements:
                rule = rules.setdefault("degree", {})
                rule["deny"] = ["phd", "博士"]
                rule["evidence"] = " · ".join(
                    x for x in (evidence, requirements["phd_excluded"]) if x
                )
            if "application_fee" in requirements:
                rules["fee"] = {
                    "allow": ["paid"],
                    "exclusive": True,
                    "evidence": requirements["application_fee"],
                }
        else:
            m = re.fullmatch(
                r"Next deadline: (\w+ \d+) ?(?:st|nd|rd|th) (20\d\d \d\d:\d\d) CET(?: \(noon\))?",
                line,
            )
            if not m:
                raise ValueError("Unknown call")
            end = datetime.strptime(m[1] + " " + m[2], "%B %d %Y %H:%M").replace(
                tzinfo=ZoneInfo("Europe/Amsterdam")
            )
            if end.tzname() != "CET":
                raise ValueError("Inconsistent CET")
            name = "NLnet Open Source Grant"
            details.nlnet_proof(raw, page, proof, common, end)
            if requirements.get("funding"):
                rules["funding"] = {"evidence": requirements["funding"]}
        return Record(
            **common,
            id=uid(key, name if key == "oist" else end.isoformat()),
            title=name,
            url=page["url"],
            kind="research internship" if key == "oist" else "open_source grant",
            organizer=key.upper() if key == "oist" else "NLnet",
            series=key,
            edition=name.split("Research ")[-1] if key == "oist" else end.date().isoformat(),
            deadline=end.isoformat(),
            rules=rules,
        )
    if key == "ukri":
        f = raw["fields"]
        if not re.fullmatch(r"https://www\.ukri\.org/opportunity/[a-z0-9-]+/", raw["url"]):
            raise ValueError("Invalid UKRI origin")
        start = uk_date(f["Opening date"])
        end = uk_date(f["Closing date"])
        if start and end and moment(start[:10]) > moment(end[:10]):
            raise ValueError("Inverted window")
        details.ukri_proof(raw, page, proof)
        status = "unknown" if raw.get("signals", {}).get("suspended") else f["Opportunity status"]
        if status == "Open" and (end or f["Closing date"] == "Open - no closing date"):
            proof["declaration"] = status
        return Record(
            **common,
            id=uid(key, raw["url"]),
            url=raw["url"],
            title=raw["title"],
            kind="research funding",
            organizer=f.get("Funders", ""),
            program=f.get("Funding type", ""),
            status={"Open": "open", "Upcoming": "upcoming"}.get(status, "unknown"),
            opens=start,
            deadline=end,
            rules={"funding": {"allow": ["funded"], "evidence": f["Funding type"]}}
            if f.get("Funding type") in {"Grant", "Fellowship"}
            and not raw.get("signals", {}).get("no_funding")
            else {},
        )
    if key.startswith(("lever-", "board-")):
        org = key.split("-", 1)[1]
        if not valid_posting(key, raw["id"], raw["url"]):
            raise ValueError("Unreviewed job link")
        if re.search(
            r"intern program manager|internship coordinator|general interest|talent pool",
            raw["title"],
            re.I,
        ):
            return None
        return Record(
            **common,
            id=uid(key, raw["id"]),
            title=raw["title"],
            url=raw["url"],
            kind="fellowship"
            if re.search(r"\bfellowships?\b", raw["title"], re.I)
            else "internship",
            rules={"location": {"evidence": raw["place"], "allow": [fold(raw["place"])]}}
            if raw.get("place")
            else {},
            location=raw.get("place") or "",
            organizer=org,
        )
    if key == "erasmus-mundus":
        if not PROJECT.fullmatch(raw["url"]):
            raise ValueError("Invalid EU project")
        return Record(
            **common,
            id=uid(key, raw["url"]),
            url=raw["url"],
            title=raw["title"],
            kind="exchange",
            program="Erasmus Mundus Joint Masters",
        )
    if key == "simpler-grants":
        from uuid import UUID

        path = raw["path"]
        identifier = str(UUID(path.removeprefix("/opportunity/")))
        if path != f"/opportunity/{identifier}" or not raw["number"] or not raw["agency"]:
            raise ValueError("Invalid public opportunity link")
        posted = datetime.strptime(raw["posted"], "%b %d, %Y").date()
        closing = datetime.strptime(raw["closing"], "%b %d, %Y").date()
        if closing < posted or posted > observed.date():
            raise ValueError("Invalid public opportunity dates")
        if raw["status"] == "Open":
            proof["declaration"] = raw["status"]
        elif raw["status"] != "Forecasted":
            return None
        restriction = re.search(
            r"\b(invited to apply|invitation only|limited competition|single source)\b",
            raw["title"],
            re.I,
        )
        if restriction:
            proof["applicant_restriction"] = restriction[0]
            proof["eligibility"] = restriction[0]
        common["official"] = True
        return Record(
            **common,
            id=uid(key, identifier),
            url="https://simpler.grants.gov" + path,
            title=raw["title"],
            kind="grant",
            program=raw["number"],
            organizer=raw["agency"],
            deadline=closing.isoformat(),
            status="open" if proof.get("declaration") else "upcoming",
        )
    if key == "grants-gov":
        if not re.fullmatch(r"\d+", str(raw["id"])) or raw["docType"] != "synopsis":
            return None
        start, end = [
            datetime.strptime(raw[k], "%m/%d/%Y").date().isoformat() if raw[k] else ""
            for k in ("openDate", "closeDate")
        ]
        if raw["oppStatus"] == "posted" and start and end and start <= end:
            proof["declaration"] = "posted"
        common["official"] = True
        return Record(
            **common,
            id=uid(key, str(raw["id"])),
            url="https://www.grants.gov/search-results-detail/" + str(raw["id"]),
            title=raw["title"],
            kind="grant",
            program=raw["number"],
            organizer=raw["agencyName"],
            opens=start,
            deadline=end,
            status="open" if proof.get("declaration") else "unknown",
        )
    if key == "eu-funding":
        (identifier,) = raw["identifier"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier):
            return None
        return Record(
            **common,
            id=uid(key, identifier),
            url="https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/topic-details/"
            + identifier,
            title=raw["title"][0],
            kind="grant",
            program=identifier,
        )
    if key == "grants-rss" and parse_url(raw["link"]).host in {"www.grants.gov", "grants.gov"}:
        return Record(
            **common, id=uid(key, raw["link"]), title=raw["title"], url=raw["link"], kind="grant"
        )
    raise ValueError("Unhandled observation")


def checked_pages(key, receipt, now):
    from tools.ledger import check_audit

    url, policy, limit = registry()[key]
    pages = receipt["pages"]
    check_audit(receipt, policy)
    if (
        receipt["source"] != key
        or not pages
        or receipt.get("error")
        or receipt.get("status") != 200
        or receipt.get("egress") != "direct"
        or not len(pages) < receipt["requests"] <= limit
        or moment(receipt["attempted"]) > now
        or len(pages) >= limit
    ):
        raise ValueError("No direct receipt")
    requests = list(requests_for(key, url, limit))
    if len(pages) > len(requests):
        raise ValueError("Unexpected page")
    seen = set()
    for i, (page, (address, _)) in enumerate(zip(pages, requests, strict=False)):
        if "scanned" in page:
            size = page["scanned"]
            invalid = page.get("malformed", 0)
            if (
                not key.startswith(("board-", "lever-"))
                or type(size) is not int
                or type(invalid) is not int
                or invalid < 0
                or size < len(page["rows"]) + invalid
            ):
                raise ValueError("Invalid listing counts")
            if (
                key.startswith("lever-")
                and limit > 2
                and (
                    size > PAGE_SIZE
                    or (size < PAGE_SIZE and i != len(pages) - 1)
                    or (receipt["complete"] and i == len(pages) - 1 and size == PAGE_SIZE)
                )
            ):
                raise ValueError("Invalid page boundary")
        if (
            page["url"] != address
            or not re.fullmatch("[0-9a-f]{64}", page["sha256"])
            or page["sha256"] in seen
            or moment(page["observed"]) > moment(receipt["attempted"])
            or not isinstance(page["rows"], list)
            or (not page["rows"] and "scanned" not in page)
        ):
            raise ValueError("Invalid observation")
        seen.add(page["sha256"])
    return pages


def erasmus_terms(receipt, now):
    (page,) = checked_pages("erasmus-guide", receipt, now)
    lines = [r["line"] for r in page["rows"]]
    study = next((x for x in lines if "last year of bachelor studies" in x), "")
    graduate = next((x for x in lines if x.startswith("graduate before the master")), "")
    equivalent = next((x for x in lines if "equivalent level of learning" in x), "")
    if not (study and graduate and equivalent):
        raise ValueError("Incomplete degree requirements")
    return {
        "url": page["url"],
        "sha256": page["sha256"],
        "observed": page["observed"],
        "degree": " · ".join([study, graduate, equivalent]),
    }


def import_feed(key, receipt, now):
    if key in campus.URLS or key == sydney.SOURCE:
        pages = checked_pages(key, receipt, now)
        expected = sydney.URLS if key == sydney.SOURCE else campus.URLS[key]
        if not receipt["complete"] or tuple(p["url"] for p in pages) != expected:
            raise ValueError("Incomplete admissions evidence")
        return [from_row(key, p["rows"][0], p, now) for p in pages], 0
    if key == summer.WHOI:
        if not receipt.get("complete"):
            raise ValueError("Missing summer guidance")
        return [summer.whoi_record(checked_pages(key, receipt, now))], 0
    if key == details.KAUST:
        if not receipt.get("complete"):
            raise ValueError("Missing VSRP page")
        return list(details.kaust_records(checked_pages(key, receipt, now), uid)), 0
    records = []
    rejected = 0
    for page in checked_pages(key, receipt, now):
        rejected += page.get("malformed", 0)
        for raw in page["rows"]:
            try:
                item = from_row(key, raw, page, now)
                if item:
                    records.append(item)
            except (TypeError, KeyError, ValueError, IndexError, AttributeError, OverflowError):
                rejected += 1
    if not records and not (
        key.startswith(("board-", "lever-"))
        and receipt["complete"]
        and not rejected
        and all("scanned" in p and not p["rows"] for p in receipt["pages"])
    ):
        raise ValueError("No valid records")
    return records, rejected


def consolidate(rows):
    chosen = {}
    for item in sorted(rows, key=lambda x: (x.status == "unavailable", not x.official, x.id)):
        # Job posting IDs distinguish openings even when title and location coincide.
        # A shared calendar, programme URL or grant number can span several editions.
        key = (
            (item.series, item.edition)
            if item.series and item.edition
            else (normalize_url(item.url), item.edition)
        )
        if item.source in {"simpler-grants", "grants-gov"} and item.program:
            key = (
                "us-grant",
                fold(item.program),
                item.edition,
                tuple(re.findall(r"\b20\d\d\b", item.title)),
            )
        if item.source.startswith(("board-", "lever-")):
            key = ("placement", item.source, item.id)
        if key not in chosen:
            chosen[key] = item
            continue
        primary = chosen[key]
        if primary.model_dump() == item.model_dump() or item.status == "unavailable":
            continue
        if primary.id == item.id:
            for k in ("opens", "deadline", "status", "title", "url"):
                if getattr(primary, k) != getattr(item, k) and k not in primary.conflicts:
                    primary.conflicts.append(k)
            continue
        primary.alternatives.append(
            {
                "id": item.id,
                "url": item.url,
                "source": item.source,
                "observed": item.observed,
                "evidence": item.evidence,
            }
        )
        for k in ("opens", "deadline", "status"):
            a, b = getattr(primary, k), getattr(item, k)
            if a and b and a != b and "unknown" not in {a, b}:
                primary.conflicts.append(k)
    result = sorted(chosen.values(), key=lambda x: x.id)
    if len({r.id for r in result}) != len(result):
        raise ValueError("Identity collision")
    return result


def derive(site, receipts, now, previous=None):
    payload = json.loads((site / "data/opportunities.json").read_bytes())
    dataset = DatasetV1.model_validate(payload)
    rows = list(legacy_records(dataset))
    config = json.loads((SOURCES_DIR / "aperture.json").read_bytes())
    feeds = registry()
    sources = {
        s.id: {"url": s.homepage, "origin": "horizon", "snapshot": payload["dataset_version"]}
        for s in load_registry().enabled_sources()
    }
    for key, (url, policy, _) in feeds.items():
        if key not in receipts:
            sources[key] = {"url": url, "policy": policy}
    supplements = {}
    guide = None
    for key, receipt in sorted(receipts.items()):
        url, policy, _ = feeds[key]
        info = sources[key] = {
            "url": url,
            "policy": policy,
            "attempted": receipt["attempted"],
            "run": receipt["run"],
            "requests": receipt.get("requests", 0),
        }
        try:
            if key == tokyo.SOURCE:
                (page,) = checked_pages(key, receipt, now)
                if not receipt["complete"]:
                    raise ValueError("Incomplete host evidence")
                tokyo.attach(rows, page)
                info.update(scope="programme_guidance", rejected=0, complete=True)
                continue
            if key in GUIDES and key != "mozilla-2027":
                (page,) = checked_pages(key, receipt, now)
                (raw,) = page["rows"]
                verified_facts(key, raw)
                supplements[key] = page
                info.update(scope="programme_guidance", rejected=0, complete=receipt["complete"])
                continue
            if key == "erasmus-guide":
                guide = erasmus_terms(receipt, now)
                info["scope"] = "programme_guidance"
                info.update(rejected=0, complete=receipt["complete"])
                continue
            extra, rejected = import_feed(key, receipt, now)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
            info["error"] = receipt.get("error", type(exc).__name__)
            if previous and key != tokyo.SOURCE:
                for row in previous.items:
                    if row.source == key:
                        rows.append(
                            row.model_copy(
                                update={
                                    "status": "closed" if row.status == "closed" else "unavailable"
                                }
                            )
                        )
            continue
        info.update(rejected=rejected, complete=receipt["complete"])
        if not extra:
            info["empty_valid"] = True
        if key == "erasmus-mundus" and guide:
            for row in extra:
                row.evidence.update(eligibility=guide["degree"], guidance=guide)
                # Legacy v1 exposes the text. The separate rule tree models the alternatives.
                row.rules["degree"] = {
                    "evidence": guide["degree"],
                    "expires": min(
                        moment(row.expires), moment(guide["observed"]) + timedelta(hours=36)
                    ).isoformat(),
                }
        rows.extend(extra)
    for key, page in supplements.items():
        attach(key, rows, page)
    old = {x.id: x for x in previous.items} if previous else {}
    # A missing listing cannot establish withdrawal or cancellation.
    current = {r.id for r in rows}
    for item in old.values():
        if item.id not in current and item.source in feeds:
            rows.append(
                item.model_copy(
                    update={"status": "closed" if item.status == "closed" else "unavailable"}
                )
            )
    rows = consolidate(rows)
    similar = defaultdict(list)
    providers = config["board_review"]["providers"]
    for key, (name, listing) in providers.items():
        sources[key].update(publisher=name, sample=listing)
    for row in rows:
        if row.source in providers:
            row.organizer = providers[row.source][0]
        if row.source.startswith(("board-", "lever-")) and row.status != "unavailable":
            similar[row.source, fold(row.title), fold(row.location)].append(row.id)
    for (key, _, _), ids in sorted(similar.items()):
        if len(ids) > 1:
            sources[key].setdefault("review_groups", []).append(sorted(ids))
    for row in rows:
        row.layer = classify(row, now)
        prior = old.get(row.id)
        if prior and prior.model_dump(exclude={"updated"}) == row.model_dump(exclude={"updated"}):
            row.updated = prior.updated
        else:
            row.updated = now.isoformat()
    source_health.annotate(site, sources, rows, previous, receipts, config, now, dataset)
    return Index(generated=now.isoformat(), sources=sources, items=rows, attribution=ATTRIBUTION)


def graph(index):
    entities = defaultdict(list)
    for item in index.items:
        for key in ("source", "organizer", "location", "field", "program", "series", "kind"):
            value = getattr(item, key)
            if value:
                entities[key + ":" + fold(value)].append(item.id)
    return dict(sorted(entities.items()))


def measurements(index, semantics=None):
    active = [i for i in index.items if i.layer != "archive"]
    at = moment(index.generated)
    return dict(
        total=len(index.items),
        **population(index, semantics or project(index)),
        active=len(active),
        layers=Counter(i.layer for i in index.items),
        sources=Counter(i.source for i in index.items),
        conflicts=sum(bool(i.conflicts) for i in index.items),
        evidence_fresh=sum(
            bool(
                i.observed
                and i.expires
                and moment(i.observed) <= at < moment(i.expires)
                and i.status != "unavailable"
            )
            for i in active
        ),
        eligibility_notes=sum(bool(i.evidence.get("eligibility")) for i in active),
        rule_fields=Counter(k for i in active for k in i.rules),
    )


def subscriptions(index):
    from email.utils import format_datetime
    from xml.etree.ElementTree import Element, SubElement, tostring

    root = Element("rss", version="2.0")
    channel = SubElement(root, "channel")
    SubElement(channel, "title").text = "OPin · Verified Index"
    SubElement(channel, "link").text = "https://styayur.github.io/OPin/"
    SubElement(channel, "description").text = (
        "Declarations at " + index.generated + ". Check expiry before applying."
    )
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//OPin//Nexus v1//EN", "METHOD:PUBLISH"]
    stamp = moment(index.generated).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    for r in sorted(index.items, key=lambda r: (r.deadline or "9999", r.id)):
        if r.layer != "verified":
            continue
        item = SubElement(channel, "item")
        SubElement(item, "guid", isPermaLink="false").text = r.id
        SubElement(item, "title").text = r.title
        SubElement(item, "link").text = r.url
        SubElement(item, "description").text = (
            f"{r.source} • observed {r.observed} • recheck {r.expires}"
            f" • deadline {r.deadline or 'unspecified'}"
        )
        SubElement(item, "pubDate").text = format_datetime(
            moment(r.updated).astimezone(UTC), usegmt=True
        )
        if not r.deadline:
            continue
        start = (
            "DTSTART;VALUE=DATE:" + r.deadline.replace("-", "")
            if len(r.deadline) == 10
            else "DTSTART:" + moment(r.deadline).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                "UID:" + r.id + "@opin",
                "DTSTAMP:" + stamp,
                start,
                "SUMMARY:" + _fold(r.title),
                "URL:" + r.url,
                "TRANSP:TRANSPARENT",
                "DESCRIPTION:" + _fold(f"{r.source} • recheck {r.expires}"),
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return {
        "feed.xml": tostring(root, encoding="utf-8", xml_declaration=True).decode(),
        "calendar.ics": "\r\n".join(_wrap(line) for line in lines) + "\r\n",
    }


def save(path, data):
    write_atomic(
        path, json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
    )


def openapi():
    files = {
        "index": "Full snapshot, including evidence, source receipts and expiration times",
        "schema": "JSON Schema for the snapshot",
        "graph": "Entity keys to opportunity IDs",
        "terms": "Cross-language search terms",
        "semantics": "Semantic facets, evidence locators and local eligibility rules by record ID",
        "semantics-schema": "JSON Schema for the version 1 semantic extension",
        "health": "Source health and diagnostic counters at generation time",
        "actionability": "Evidence coverage by type, opening, applicant, publisher and field",
        "metrics": "Quality and coverage as of the snapshot",
        "changes": "Latest delta from base to version. Refetch the snapshot on base mismatch.",
        "observations": "Redacted direct feed observations and page hashes",
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "OPin static data",
            "version": "1.1.0",
            "description": "Static files. Query locally with opindex or MCP.",
        },
        "servers": [{"url": "./"}],
        "paths": {
            "/" + k + ".json": {
                "get": {
                    "operationId": "get" + k.title(),
                    "summary": text,
                    "responses": {
                        "200": {
                            "description": text,
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "./schema.json"}
                                    if k == "index"
                                    else {"$ref": "./semantics-schema.json"}
                                    if k == "semantics"
                                    else {"type": "object"}
                                }
                            },
                        }
                    },
                }
            }
            for k, text in files.items()
        },
    }


def portal(site):
    source = Path(__file__).resolve().parents[1] / "crawler/static"
    classic = site / "classic.html"
    home = site / "index.html"
    if b'id="results"' in home.read_bytes():
        classic.write_bytes(home.read_bytes())
    if not classic.exists():
        raise ValueError("Missing Horizon snapshot")
    home.write_bytes((source / "nexus.html").read_bytes())
    for name in ("nexus.css", "cognition.js", "nexus.js"):
        (site / "assets" / name).write_bytes((source / name).read_bytes())
    save(site / "api/v1/openapi.json", openapi())


def extensions(index):
    semantics = project(index)
    return {
        "semantics": semantics,
        "semantics-schema": SemanticIndex.model_json_schema(),
        "metrics": measurements(index, semantics),
        "actionability": grouped(index, semantics, moment(index.generated)),
        "health": {
            "generated": index.generated,
            "sources": {key: info["health"] for key, info in index.sources.items()},
        },
    }


def verify(site):
    dest = site / "api/v1"
    source = Path(__file__).resolve().parents[1] / "crawler/static"
    index = Index.read(dest / "index.json")
    at = moment(index.generated)
    if at.tzinfo is None or at > datetime.now(UTC) + timedelta(minutes=1):
        raise ValueError("Invalid snapshot timestamp")
    if any(
        not r.updated
        or moment(r.updated) > at
        or (r.observed and moment(r.observed) > at)
        or r.layer != classify(r, at)
        for r in index.items
    ):
        raise ValueError("Inconsistent availability")
    expected = derive(site, json.loads((dest / "observations.json").read_bytes()), at, index)
    if expected != index:
        raise ValueError("Index does not match evidence")
    delta = json.loads((dest / "changes.json").read_bytes())
    if delta["version"] != index.generated or (delta["base"] and moment(delta["base"]) >= at):
        raise ValueError("Inconsistent change version")
    seen = set()
    for change in delta["changes"]:
        if change["id"] in seen or change["op"] not in {"insert", "update", "remove"}:
            raise ValueError("Ambiguous change")
        seen.add(change["id"])
    if {r.id for r in index.items if r.updated == index.generated} != {
        c["id"] for c in delta["changes"] if c["op"] != "remove"
    }:
        raise ValueError("Change coverage mismatch")
    for name, value in [
        ("schema", Index.model_json_schema()),
        *extensions(index).items(),
        ("terms", TERMS),
        ("graph", graph(index)),
        ("openapi", openapi()),
    ]:
        if json.loads((dest / (name + ".json")).read_bytes()) != value:
            raise ValueError("Stale " + name)
    for name, content in subscriptions(index).items():
        if (dest / name).read_bytes() != content.encode():
            raise ValueError("Stale subscription " + name)
    for file in (
        "nexus.html",
        "cognition.js",
        "nexus.js",
        "nexus.css",
        "app.js",
        "style.css",
        "locale.js",
    ):
        target = site / "index.html" if file == "nexus.html" else site / "assets" / file
        if target.read_bytes() != (source / file).read_bytes():
            raise ValueError("Stale asset " + file)
    for page, assets in [
        ("index.html", ["nexus.css", "cognition.js", "nexus.js"]),
        ("classic.html", ["style.css", "locale.js", "app.js"]),
    ]:
        html = (site / page).read_text(encoding="utf8")
        if any(f'"assets/{asset}?v={__version__}"' not in html for asset in assets):
            raise ValueError("Stale asset reference in " + page)


def build(site, folders, now):
    dest = site / "api/v1"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "index.json"
    history = dest / "observations.json"
    previous = Index.read(path) if path.exists() else None
    receipts = json.loads(history.read_bytes()) if history.exists() else {}
    for folder in folders:
        if not folder.name.isdigit() or not folder.is_dir():
            raise ValueError("Use a numeric Actions run directory")
        for file in sorted(folder.glob("*.json")):
            obs = json.loads(file.read_bytes())
            obs["run"] = folder.name
            if file.stem in receipts and moment(receipts[file.stem]["attempted"]) >= moment(
                obs["attempted"]
            ):
                if receipts[file.stem] != obs:
                    raise ValueError("Refusing older or conflicting receipt")
            receipts[file.stem] = obs
    index = derive(site, receipts, now, previous)
    old = {i.id: i for i in previous.items} if previous else {}
    changes = []
    for row in index.items:
        prior = old.pop(row.id, None)
        if prior != row:
            changes.append(
                dict(
                    id=row.id,
                    op="update" if prior else "insert",
                    fields=[
                        k
                        for k, v in row.model_dump().items()
                        if not prior or v != getattr(prior, k)
                    ],
                )
            )
    if (
        not previous
        or changes
        or old
        or previous.sources != index.sources
        or previous.attribution != index.attribution
    ):
        save(
            dest / "changes.json",
            dict(
                base=previous.generated if previous else None,
                version=index.generated,
                changes=changes + [dict(id=k, op="remove") for k in old],
            ),
        )
    else:
        index.generated = previous.generated
    for name, content in subscriptions(index).items():
        write_atomic(dest / name, content)
    save(history, receipts)
    save(dest / "graph.json", graph(index))
    for name, data in extensions(index).items():
        save(dest / (name + ".json"), data)
    save(dest / "terms.json", TERMS)
    save(dest / "schema.json", Index.model_json_schema())
    save(path, index.model_dump())
    portal(site)
    print(index.generated, Counter(i.layer for i in index.items))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folders", type=Path, nargs="*")
    parser.add_argument("--site", type=Path, default=Path("docs"))
    args = parser.parse_args()
    build(args.site, args.folders, datetime.now(UTC))
