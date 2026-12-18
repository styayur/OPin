"""Strict, one-off validation for explicitly reviewed opportunity pages."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from crawler.security.client import RestrictedClient
from crawler.security.network import GuardPolicy

# An explicit development shortlist. Never read URLs from workflow input.
PAGES = {
    "cern": (
        "careers.cern",
        [
            "/jobs/" + slug + "/"
            for slug in (
                "tsc-me",
                "tsc-co",
                "tsc-admin",
                "cern-openlab-summer-student-programme-2027",
                "cern-summer-student-programme-2026-member-and-non-member-state",
                "short-term-internship-2027-mechanical-engineering",
                "short-term-internship-2027-data-science-ai-analytics",
            )
        ],
    ),
    "gsoc": ("developers.google.com", ["/open-source/gsoc/timeline"]),
    "doe": ("science.osti.gov", ["/wdts/suli/Key-Dates", "/wdts/cci/Key-Dates"]),
    "esa": ("education.esa.int", ["/training_current_opportunities/"]),
    "iuk": ("apply-for-innovation-funding.service.gov.uk", ["/competition/search/"]),
    "ukri": (
        "www.ukri.org",
        ["/opportunity/?filter_order=closing_date&filter_status%5B0%5D=open&filter_submitted=true"],
    ),
}


def clean(s):
    return " ".join(s.split())


def fields(key, soup, url):
    for tag in soup.select("script,style,noscript,nav,footer"):
        tag.decompose()
    main = soup.find("main") or soup
    title = clean((main.find("h1") or soup.title or main).get_text(" ", strip=True))[:160]
    body = clean(main.get_text(" ", strip=True))
    result = {"title": title}
    if key in {"esa", "doe"}:
        result["table"] = [
            [clean(td.get_text(" ", strip=True))[:130] for td in tr.select("th,td")[:6]]
            for tr in main.select("tr")[:12]
        ]
    if key in {"ukri", "iuk", "esa"}:
        links = []
        for a in main.select("a[href]"):
            target = urljoin(url, a["href"])
            parts = urlsplit(target)
            if parts.netloc != urlsplit(url).netloc or parts.scheme != "https" or parts.query:
                continue
            if not re.match(
                r"/(opportunity/[^/]+|competition/\d+/overview/|apply-for-)", parts.path
            ):
                continue
            parent = a.find_parent(["article", "li"])
            if not parent or len(parent.get_text()) > 6000:
                parent = a.find_parent("h2") or a.parent
                parent = parent.parent
            if len(parent.get_text()) > 6000:
                continue
            text = clean(parent.get_text(" ", strip=True))
            info = [
                m[0][:135]
                for m in re.finditer(
                    r"(?:clos(?:es|ing date)|opening date|opens|"
                    r"opportunity status|deadline)\s*:?\s*.{0,75}",
                    text,
                    re.I,
                )
            ]
            links.append([target[:300], clean(a.get_text(" ", strip=True))[:140], info[:4]])
            if len(links) == 18:
                break
        result["links"] = links
    if key == "cern":
        result["dates"] = re.findall(r"(?:Before|Deadline|Applications close).{0,58}", body, re.I)[
            :2
        ]
        result["criteria"] = [
            clean(t.get_text(" ", strip=True))[:180]
            for t in main.select("li")
            if re.search(r"student|national of|semesters|enrolled", t.get_text(), re.I)
        ][:2]
    if key == "gsoc":
        result["timeline"] = [
            m[0]
            for m in re.finditer(
                r".{0,32}(?:20\d\d Timeline|GSoC contributor application "
                r"(?:period begins|deadline))",
                body,
                re.I,
            )
        ][:4]
    return result


def main():
    report = {}
    for key, (host, paths) in PAGES.items():
        policy = GuardPolicy(
            allowed_hosts=frozenset([host]), allowed_paths=tuple(p.split("?")[0] for p in paths)
        )
        with RestrictedClient(
            policy, max_requests=len(paths) * 2 + 1, requests_per_second=0.5
        ) as client:
            client.enforce_robots = True
            rows = []
            for path in paths:
                url = "https://" + host + path
                r = client.get(url)
                row = {
                    "url": url,
                    "http": r.status,
                    "error": r.error,
                    "at": datetime.now(UTC).isoformat(),
                }
                if r.ok and r.media_type == "text/html":
                    row["fields"] = fields(key, BeautifulSoup(r.text(), "lxml"), url)
                rows.append(row)
                if not client.requests_left or r.error == "blocked_policy":
                    break
            report[key] = {
                "requests": client.stats.requests,
                "egress": client.egress_mode(),
                "rows": rows,
            }
            print(key, client.egress_mode(), [r["http"] for r in rows])
    Path("review.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
