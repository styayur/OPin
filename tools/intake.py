"""Capture only the whitelisted fields from public feeds. Never persist API tokens."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from bs4 import BeautifulSoup

from crawler.config import SOURCES_DIR
from crawler.publish import write_atomic
from crawler.security.client import RestrictedClient
from crawler.security.network import GuardPolicy
from crawler.security.urls import parse_url

OUT = Path("dist/intake")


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
    return config["feeds"]


def requests_for(key, url, limit):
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
        else:
            yield url, None
            break


def project(key, body):
    if key in {"oist", "nlnet"}:
        soup = BeautifulSoup(body, "lxml")
        lines = [" ".join(p.stripped_strings) for p in soup.select("tr,p,h1,h2,h3,li")]
        if key == "nlnet":
            return [
                {"line": x} for x in lines if re.search("next deadline", x, re.I) and len(x) < 160
            ]
        return [
            {"line": x}
            for x in lines
            if re.match(
                r"(Spring|Fall) 20\d\d Internship|Those who are currently enrolled"
                r"|Current or graduated PhD",
                x,
            )
            and len(x) < 650
        ]
    data = json.loads(body)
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
            )
            for r in data
            for c in r["confs"]
            if 2025 <= int(c["year"]) <= 2028
        ]
    raise ValueError(key)


def collect(key, spec):
    url, _, limit = spec
    parts = parse_url(url)
    policy = GuardPolicy(frozenset([parts.host]), (parts.path,))
    receipt = {"source": key, "pages": [], "complete": False}
    with RestrictedClient(
        policy,
        max_requests=limit,
        max_redirects=0,
        max_bytes=8000000 if key == "ccfddl" else 2500000,
    ) as client:
        client.enforce_robots = True
        try:
            for address, payload in requests_for(key, url, limit):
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
                rows = project(key, response.body)
                if not rows:
                    if receipt["pages"] and payload:
                        receipt["complete"] = True
                    else:
                        receipt["error"] = "empty"
                    break
                if any(p["rows"] == rows for p in receipt["pages"]):
                    receipt["error"] = "repeated_page"
                    break
                receipt["pages"].append(
                    dict(url=address, observed=when, sha256=response.content_hash, rows=rows)
                )
                if not payload or len(rows) < 100:
                    receipt["complete"] = True
                    break
        except Exception as exc:
            receipt["error"] = type(exc).__name__
        receipt["attempted"] = datetime.now(UTC).isoformat()
        return receipt


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for key, spec in registry().items():
        result = collect(key, spec)
        write_atomic(OUT / (key + ".json"), json.dumps(result, ensure_ascii=False))
        print(
            {k: v for k, v in result.items() if k != "pages"},
            sum(len(p["rows"]) for p in result["pages"]),
        )


if __name__ == "__main__":
    main()
