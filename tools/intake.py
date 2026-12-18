"""Strict, one-off validation for explicitly reviewed opportunity pages."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path


from bs4 import BeautifulSoup

from crawler.security.client import RestrictedClient
from crawler.security.network import GuardPolicy

# An explicit development shortlist. Never read URLs from workflow input.
PAGES = {
    "amgen": (
        "amgenscholars.com",
        [
            "/university/" + school + "/"
            for school in (
                "the-university-of-tokyo",
                "kyoto-university",
                "international-institution-of-information-technology-hyderabad",
            )
        ],
    )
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
    result["dates"] = re.findall(r"APPLICATION DEADLINE:\s*\d{1,2} \w+ 20\d\d", body, re.I)
    result["heading"] = [clean(h.get_text(" ", strip=True))[:95] for h in main.select("h1,h2")[:3]]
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
