"""Capture only the whitelisted fields from public feeds. Never persist API tokens."""

import argparse
import json
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from bs4 import BeautifulSoup

from crawler import campus, details, summer, sydney, tokyo
from crawler.config import SOURCES_DIR
from crawler.health import feed_delay, host_holds, prior_attempts
from crawler.programmes import GUIDES, extract
from crawler.publish import write_atomic
from crawler.security.client import RestrictedClient
from crawler.security.network import GuardPolicy
from crawler.security.urls import parse_url
from tools.ledger import feed_audit

OUT = Path("dist/intake")
PAGE_SIZE = 40
FIXED = {**campus.URLS, **summer.URLS, sydney.SOURCE: sydney.URLS}
HTML = {
    *GUIDES,
    *FIXED,
    tokyo.SOURCE,
    details.KAUST,
    "oist",
    "nlnet",
    "ukri",
    "simpler-grants",
    "erasmus-mundus",
    "erasmus-guide",
}
# Minimal facts only. Never persist form fields or the publisher's full paragraphs.
FACTS = {
    "oist": {
        "home_approval": (
            "Currently enrolled students must have approval from their home institution.",
            "Home institution approval required if enrolled",
        ),
        "discipline": (
            "academic background of applicants should be appropriate to their desired host unit",
            "Academic background should fit the host unit",
        ),
        "phd_excluded": (
            "Current or graduated PhD students are not eligible",
            "Current and former PhD students ineligible",
        ),
        "application_fee": (
            "The application fee for the Research Internship Program is 5,000 JPY.",
            "5000 JPY",
        ),
        "english_score": (
            "English Proficiency Score (iELTS/TOEFL) is not required for the Research Internship",
            "IELTS or TOEFL optional",
        ),
        "duration": (
            "a minimum of 4 months (120 days) to a maximum of 6 months",
            "4 to 6 months",
        ),
        "transcript": ("Transcript and Diploma", "Transcript and diploma"),
        "enrollment": (
            "please upload a certificate of enrollment from your institution",
            "Enrolment certificate if no diploma yet",
        ),
        "statement": ("Statement of Purpose", "Statement of purpose"),
        "cv": ("Curriculum Vitae (CV)", "CV"),
        "references": (
            "Applicants must submit 1 to 3 letters of recommendation in English from professorial",
            "1 to 3 academic references in English",
        ),
        "id": (
            "you can upload other government-issued identification documents instead",
            "Passport or government ID",
        ),
        "photo": ("ID Photo", "ID photo"),
    },
    "nlnet": {
        "open_license": (
            "Software, hardware and content must be released under open licences",
            "Open licence required",
        ),
        "eu_scope": (
            "Our EU-supported funds require a strong European dimension",
            "EU-supported funds require a strong European dimension",
        ),
        "human_authorship": (
            "Proposals and projects should be made by humans, not AI",
            "Human-authored proposals expected",
        ),
        "funding": (
            "Through this form you can request financial support for your project.",
            "Project funding available to apply for",
        ),
    },
}


def registry():
    config = json.loads((SOURCES_DIR / "aperture.json").read_bytes())
    review = config["review"]
    if not (
        review["decision"] == "approved"
        and review["reviewed_by"]
        and review["robots"]
        and datetime.fromisoformat(review["reviewed_at"]).date() <= datetime.now(UTC).date()
    ):
        raise ValueError("Feed review missing")
    details.check_registry(config)
    campus.check_registry(config)
    spec = config["programme_review"]["sources"][sydney.SOURCE]
    if (
        config["feeds"][sydney.SOURCE] != [sydney.URLS[0], sydney.POLICY, 3]
        or spec["urls"] != list(sydney.URLS)
        or spec["policy"] != sydney.POLICY
        or not spec["scope"]
        or not spec["basis"]
    ):
        raise ValueError("Unreviewed scholarship endpoint")
    review = config["programme_review"]["sources"][tokyo.SOURCE]
    if (
        config["feeds"][tokyo.SOURCE] != [tokyo.URL, tokyo.POLICY, 2]
        or review["urls"] != [tokyo.URL]
        or review["policy"] != tokyo.POLICY
        or not review["scope"]
        or not review["basis"]
    ):
        raise ValueError("Unreviewed university endpoint")
    boards = config["board_review"]
    if (
        not boards["reviewed_by"]
        or not boards["scope"]
        or datetime.fromisoformat(boards["reviewed_at"]).date() > datetime.now(UTC).date()
    ):
        raise ValueError("Missing job board review")
    for key, (employer, sample) in boards["providers"].items():
        provider, slug = key.split("-", 1)
        url, policy, limit = config["feeds"][key]
        if provider == "board":
            expected = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
            post = rf"https://job-boards\.greenhouse\.io/{re.escape(slug)}/jobs/\d+"
        elif provider == "lever":
            expected = f"https://api.lever.co/v0/postings/{slug}?mode=json"
            post = rf"https://jobs\.lever\.co/{re.escape(slug)}/[a-f0-9-]{{36}}"
        else:
            raise ValueError("Unreviewed posting provider")
        if (
            not employer
            or not re.fullmatch("[a-z0-9-]+", slug)
            or not re.fullmatch(post, sample)
            or url != expected
            or not 2 <= limit <= 15
            or policy != boards[provider]["api"]
            or not boards[provider]["robots_sha256"]
        ):
            raise ValueError("Unreviewed job endpoint")
    return config["feeds"]


def requests_for(key, url, limit):
    if key in FIXED:
        for link in FIXED[key]:
            yield link, None
        return
    if key == details.KAUST:
        yield details.KAUST_GUIDE, None
        yield details.KAUST_LIST, None
        return
    for page in range(1, limit):
        if key == "grants-gov":
            yield url, {"oppStatuses": "posted", "rows": 100, "startRecordNum": (page - 1) * 100}
        elif key == "eu-funding":
            params = {
                "query": {
                    "bool": {
                        "must": [
                            {"terms": {"type": ["1", "2", "8"]}},
                            {"terms": {"status": ["31094501", "31094502"]}},
                        ]
                    }
                },
                "languages": ["en"],
                "displayFields": [
                    "type",
                    "identifier",
                    "title",
                    "status",
                    "startDate",
                    "deadlineDate",
                    "deadlineModel",
                    "frameworkProgramme",
                    "callIdentifier",
                ],
            }
            yield (
                url + f"?apiKey=SEDIA&text=***&pageSize=100&pageNumber={page}",
                {k: (k + ".json", json.dumps(v), "application/json") for k, v in params.items()},
            )
        elif key == "erasmus-mundus":
            yield (url if page == 1 else f"{url}?page={page - 1}"), None
        elif key == "simpler-grants":
            yield (url if page == 1 else f"{url}?page={page}"), None
        elif key == "ukri":
            yield (url if page == 1 else url + f"page/{page}/"), None
        elif key.startswith("lever-") and limit > 2:
            yield f"{url}&skip={(page - 1) * PAGE_SIZE}&limit={PAGE_SIZE}", None
        else:
            yield url, None
            break


def grants_table(body):
    """Use one responsive table row at a time. Never infer status from search filters."""
    soup = BeautifulSoup(body, "lxml")
    rows = []
    for table in soup.select("table"):
        labels = [" ".join(h.stripped_strings) for h in table.select("thead th")]
        if labels[:4] != ["Close date", "Status", "Title", "Agency"]:
            continue
        for tr in table.select("tbody tr"):
            cols = tr.find_all("td", recursive=False)
            if len(cols) != len(labels):
                continue
            anchors = cols[2].select("a[href]")
            if len(anchors) != 1:
                continue
            href = anchors[0]["href"]
            if not re.fullmatch(r"/opportunity/[a-f0-9-]{36}", href):
                continue
            # Select the data column, not the duplicated mobile header.
            cells = [c.select_one("div.flex-2") for c in cols[:4]]
            if not all(cells) or not cells[2].find("a", href=href):
                continue
            fields = [" ".join(c.stripped_strings) for c in cells]
            agency, sep, extra = fields[3].partition(" Posted date")
            posted = re.match(r"\s*:\s*([A-Z][a-z]{2} \d{1,2}, 20\d\d)\b", extra)
            number = re.search(r"Number\s*:\s*(\S.{0,99})$", fields[2])
            if not sep or not posted or not number or not agency:
                continue
            rows.append(
                dict(
                    path=href,
                    title=" ".join(anchors[0].stripped_strings),
                    number=number[1],
                    agency=agency,
                    posted=posted[1],
                    status=fields[1],
                    closing=fields[0],
                )
            )
    return rows


PROJECT = re.compile(r"https://erasmus-plus\.ec\.europa\.eu/projects/search/details/[0-9]{9}")


def erasmus_catalogue(body):
    soup = BeautifulSoup(body, "lxml")
    rows = []
    for link in soup.select("a[href]"):
        url = link["href"]
        if not PROJECT.fullmatch(url):
            continue
        # Bound each name to one project. Consortium website links are not fetched.
        title = link.find_previous("a", href=True)
        if not title or PROJECT.fullmatch(title["href"]):
            continue
        box = next((p for p in link.parents if p.find("a", href=title["href"])), None)
        if not box or len(box.find_all("a", href=PROJECT)) != 1:
            continue
        text = " ".join(title.stripped_strings)
        if not 4 <= len(text) <= 300 or text.startswith("http"):
            continue
        rows.append(dict(title=text, url=url))
    return rows


def project(key, body, *, stats=None):
    if key in campus.URLS:
        return campus.page(key, body)
    if key == sydney.SOURCE:
        return sydney.project(body)
    if key == tokyo.SOURCE:
        return tokyo.project(body)
    if key in summer.URLS:
        return summer.page(key, body, stats=stats)
    if key == details.KAUST:
        return details.kaust_page(body)
    if key in GUIDES:
        return extract(key, body)
    if key == "erasmus-mundus":
        return erasmus_catalogue(body)
    if key == "erasmus-guide":
        soup = BeautifulSoup(body, "lxml")
        lines = [" ".join(x.stripped_strings) for x in soup.select("li,p")]
        return [
            {"line": x}
            for x in lines
            if len(x) < 240
            and re.match(
                "have a bachelor|graduate before the master|"
                "You may also apply if you demonstrate|Masters may also offer full scholarships",
                x,
            )
        ]
    if key == "simpler-grants":
        return grants_table(body)
    if key == "ukri":
        soup = BeautifulSoup(body, "lxml")
        rows = []
        for link in soup.select("h3 a[href]"):
            if not re.fullmatch(r"https://www\.ukri\.org/opportunity/[a-z0-9-]+/", link["href"]):
                continue
            section = next((p for p in link.parents if p.find("dt")), None)
            if not section or len(section.select("h3 a[href]")) != 1:
                continue
            fields = {
                dt.get_text(strip=True).rstrip(":"): " ".join(
                    dt.find_next_sibling("dd").stripped_strings
                )
                for dt in section.select("dt")
                if dt.find_next_sibling("dd")
            }
            rows.append(
                dict(
                    title=" ".join(link.stripped_strings),
                    url=link["href"],
                    **details.ukri_signals(section, fields),
                    fields={
                        k: v
                        for k, v in fields.items()
                        if k
                        in {
                            "Opening date",
                            "Closing date",
                            "Opportunity status",
                            "Funders",
                            "Funding type",
                        }
                    },
                )
            )
        return rows
    if key == "grants-rss":
        from lxml import etree

        root = etree.fromstring(
            body,
            parser=etree.XMLParser(
                resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False
            ),
        )
        if root.tag != "rss" or root.getroottree().docinfo.doctype:
            raise ValueError("Invalid RSS document")
        return [
            {k: item.findtext(k) for k in ("title", "link", "pubDate")}
            for item in root.iter("item")
        ]
    if key in {"oist", "nlnet"}:
        soup = BeautifulSoup(body, "lxml")
        lines = [
            re.sub(r"\s+([.,])", r"\1", details.words(p))
            for p in soup.select("tr,p,h1,h2,h3,li,strong")
        ]
        facts = {
            field: fact
            for field, (anchor, fact) in FACTS[key].items()
            if any(anchor in line for line in lines)
        }
        if key == "nlnet":
            selected = [x for x in lines if re.match("Next deadline:", x) and len(x) < 160]
        else:
            selected = [
                x
                for x in lines
                if re.match(r"(Spring|Fall) 20\d\d Internship|Those who are currently enrolled", x)
                and len(x) < 650
            ]
        return [
            {"line": line, "requirements": facts}
            | (details.nlnet_call(soup, line) if key == "nlnet" else {})
            for line in selected
        ]
    data = json.loads(body)
    if key.startswith(("board-", "lever-")):
        rows = []
        board = key.startswith("board-")
        posts = data["jobs"] if board else data
        if not isinstance(posts, list) or (board and data["meta"]["total"] != len(posts)):
            raise ValueError("Unexpected job envelope")
        invalid = 0
        for post in posts:
            if (
                not isinstance(post, dict)
                or not isinstance(post.get("title" if board else "text"), str)
                or not post["title" if board else "text"].strip()
                or not post.get("id")
            ):
                invalid += 1
                continue
            if board and "internal_job_id" in post and post["internal_job_id"] is None:
                # A prospect post is not a vacancy.
                continue
            title = post.get("title") or post.get("text") or ""
            if re.search(
                r"\b(interns?|internships?|fellowships?|co-op|working student|research fellow|"
                r"research resident|summer student|apprenticeship|industrial placement)\b",
                title,
                re.I,
            ):
                location = post.get("location" if board else "categories") or {}
                if not isinstance(location, dict):
                    invalid += 1
                    continue
                rows.append(
                    dict(
                        id=str(post["id"]),
                        title=title,
                        url=post.get("absolute_url") or post.get("hostedUrl"),
                        place=location.get("name" if board else "location"),
                    )
                )
        if stats is not None:
            stats.update(scanned=len(posts), malformed=invalid)
        return rows
    if key == "grants-gov":
        if data["errorcode"] != 0:
            raise ValueError("Search failed")
        return [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "number",
                    "title",
                    "agencyName",
                    "openDate",
                    "closeDate",
                    "oppStatus",
                    "docType",
                )
            }
            for r in data["data"]["oppHits"]
        ]
    if key == "eu-funding":
        return [
            {
                k: r["metadata"].get(k)
                for k in (
                    "identifier",
                    "title",
                    "status",
                    "startDate",
                    "deadlineDate",
                    "type",
                    "callIdentifier",
                    "frameworkProgramme",
                )
            }
            for r in data["results"]
        ]
    if key == "ccfddl":
        return [
            dict(
                title=r["title"],
                name=r.get("description"),
                field=r.get("sub"),
                year=c["year"],
                edition=c["id"],
                place=c.get("place"),
                deadlines=[t.get("deadline") for t in c.get("timeline") or []],
                link=c.get("link")
                if isinstance(c.get("link"), str) and c["link"].startswith("https://")
                else None,
            )
            for r in data
            for c in r["confs"]
            if 2025 <= int(c["year"]) <= 2028
        ]
    raise ValueError(key)


def media_ok(key, media):
    if key in HTML:
        return media in {"text/html", "application/xhtml+xml"}
    if key == "grants-rss":
        return media in {"application/xml", "text/xml", "application/rss+xml"}
    return media == "application/json" or (
        media.startswith("application/") and media.endswith("+json")
    )


def collect(key, spec):
    url, _, limit = spec
    parts = parse_url(url)
    paths = tuple(parse_url(u).path for u, _ in requests_for(key, url, limit))
    policy = GuardPolicy(frozenset([parts.host]), paths)
    receipt = {"source": key, "pages": [], "complete": False}
    with RestrictedClient(
        policy,
        max_requests=limit,
        requests_per_second=0.5
        if key in {"simpler-grants", "erasmus-mundus", details.KAUST, *FIXED}
        else 1.0,
        max_redirects=0,
        max_bytes=8_000_000 if key in {"ccfddl", "board-spacex"} else 2_500_000,
    ) as client:
        client.enforce_robots = True
        try:
            for address, payload in requests_for(key, url, limit):
                requested = datetime.now(UTC).isoformat()
                response = (
                    client.search(address, payload=payload) if payload else client.get(address)
                )
                receipt.update(
                    status=response.status,
                    egress=client.egress_mode(),
                    requests=client.stats.requests,
                )
                if not response.ok or client.egress_mode() != "direct" or response.url != address:
                    receipt["error"] = response.error or "untrusted_response"
                    break
                when = datetime.now(UTC).isoformat()
                if not media_ok(key, response.media_type):
                    receipt["error"] = "invalid_media_type"
                    break
                stats = {}
                body = response.body
                if key in HTML:
                    body = body.decode(response.encoding, errors="strict")
                rows = project(key, body, stats=stats)
                if not rows and not stats:
                    if receipt["pages"] and payload:
                        receipt["complete"] = True
                    else:
                        receipt["error"] = "invalid_layout" if key in HTML else "empty"
                    break
                if any(
                    p["sha256"] == response.content_hash or (rows and p["rows"] == rows)
                    for p in receipt["pages"]
                ):
                    receipt["error"] = "repeated_page"
                    break
                receipt["pages"].append(
                    dict(
                        url=address,
                        observed=when,
                        sha256=response.content_hash,
                        rows=rows,
                        requested=requested,
                        status=response.status,
                        media=response.media_type,
                        **stats,
                    )
                )
                if key.startswith("lever-") and limit > 2:
                    if stats["scanned"] > PAGE_SIZE:
                        receipt["error"] = "unexpected_page_size"
                        break
                    if stats["scanned"] == PAGE_SIZE:
                        continue
                if key in {"simpler-grants", "erasmus-mundus"}:
                    # A bounded window. A page with fewer extracted rows may be incomplete.
                    continue
                if key in FIXED and address != FIXED[key][-1]:
                    continue
                if key == details.KAUST and address == details.KAUST_GUIDE:
                    continue
                if key == "ukri" and len(rows) == 10:
                    continue
                if not payload or len(rows) < 100:
                    receipt["complete"] = True
                    break
            if stats_total := sum(p.get("malformed", 0) for p in receipt["pages"]):
                receipt["malformed"] = stats_total
                if not any(p["rows"] for p in receipt["pages"]):
                    receipt.update(error="invalid_layout", complete=False)
        except Exception as exc:
            receipt["error"] = type(exc).__name__
        receipt["attempted"] = datetime.now(UTC).isoformat()
        if until := getattr(client.stats, "retry_until", None):
            receipt["retry_until"] = until
        receipt["responses"] = getattr(client.stats, "responses", [])
        receipt["audit"] = feed_audit(key, receipt, spec[1])
        return receipt


def due(config, prior, now):
    holds = host_holds(config, prior, now)
    for key, (url, _, _) in registry().items():
        if key in config["paused"] or parse_url(url).host in holds:
            continue
        previous = prior.get(key)
        if previous:
            elapsed = now - datetime.fromisoformat(previous["attempted"])
            if elapsed < feed_delay(config, previous):
                continue
        yield key


def refresh(checkpoint, folder):
    config = json.loads((SOURCES_DIR / "aperture.json").read_bytes())
    prior = json.loads(Path("docs/api/v1/observations.json").read_bytes())
    prior = prior_attempts(datetime.now(UTC)) | prior
    if checkpoint.exists():
        for key, value in json.loads(checkpoint.read_bytes()).items():
            if key not in prior or datetime.fromisoformat(
                value["attempted"]
            ) > datetime.fromisoformat(prior[key]["attempted"]):
                prior[key] = value
    candidates = list(due(config, prior, datetime.now(UTC)))
    folder.mkdir(parents=True, exist_ok=True)
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    stopped = set()

    def save():
        write_atomic(
            checkpoint,
            json.dumps(
                {
                    k: {
                        "attempted": v["attempted"],
                        "error": v.get("error"),
                        **({"retry_until": v["retry_until"]} if v.get("retry_until") else {}),
                        "failures": v.get("failures", int(bool(v.get("error")))),
                    }
                    for k, v in prior.items()
                }
            ),
        )

    save()
    print("Due:", candidates)
    for key in candidates:
        spec = config["feeds"][key]
        host = parse_url(spec[0]).host
        if host in stopped:
            continue
        if key.startswith(("board-", "lever-")) or key in GUIDES:
            time.sleep(1.2)
        last = prior.get(key, {})
        failures = last.get("failures", int(bool(last.get("error"))))
        prior[key] = {
            "attempted": (datetime.now(UTC) + timedelta(minutes=35)).isoformat(),
            "error": "interrupted",
            "failures": failures + 1,
        }
        save()
        result = collect(key, spec)
        result["failures"] = failures + 1 if result.get("error") else 0
        prior[key] = result
        save()
        if result.get("retry_until") or result.get("error") in {
            "blocked_policy",
            "access_denied",
            "rate_limited",
            "timeout",
            "connect",
        }:
            stopped.add(host)
            print(f"::warning::Stopped {host} after {key}: {result['error']}")
        write_atomic(folder / (key + ".json"), json.dumps(result, ensure_ascii=False))
        print(
            {k: v for k, v in result.items() if k not in {"pages", "audit", "responses"}},
            sum(len(p["rows"]) for p in result["pages"]),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id", type=int)
    parser.add_argument("--checkpoint", type=Path, default=Path("dist/state/aperture.json"))
    args = parser.parse_args()
    from crawler.receipts import provenance
    from tools.bundle import digest

    folder = OUT / str(args.run_id)
    refresh(args.checkpoint, folder)
    manifest = dict(
        run=folder.name,
        **provenance(),
        receipts={file.stem: digest(file) for file in folder.glob("*.json")},
    )
    write_atomic(folder / "manifest", json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
