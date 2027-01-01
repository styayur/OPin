"""Compare anonymous reads with the exact tree assembled in this Pages run."""

import hashlib
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ORIGIN = "https://styayur.github.io/OPin/"
FILES = (
    "index.html",
    "classic.html",
    "data/opportunities.json",
    "data/status.json",
    "opportunity/pku-iie-4bfdcf465463e0b3/index.html",
    "feed.xml",
    "calendar.ics",
    *("assets/" + f for f in "app.js locale.js style.css nexus.css nexus.js cognition.js".split()),
    *(
        "api/v1/" + f
        for f in (
            "index.json terms.json semantics.json actionability.json health.json metrics.json "
            "graph.json changes.json openapi.json schema.json semantics-schema.json "
            "observations.json legacy-observations.json feed.xml calendar.ics"
        ).split()
    ),
)


def stamp():
    return datetime.now(UTC).isoformat()


def manifest(site):
    return {name: hashlib.sha256((site / name).read_bytes()).hexdigest() for name in FILES}


def probe(expected, get, *, delays=(0, 10, 30, 60, 120)):
    # Only the fixed first-party paths above can become request targets.
    if expected.keys() != set(FILES) or not all(
        re.fullmatch("[a-f0-9]{64}", v) for v in expected.values()
    ):
        raise ValueError("Incomplete Pages digests")
    result = {
        "origin": ORIGIN,
        "expected": expected,
        "history": [],
        "status": "FAIL",
        **{key: os.getenv("GITHUB_" + key.upper()) for key in ("run_id", "event_name", "sha")},
    }
    for delay in delays:
        if delay:
            time.sleep(delay)
        attempts = {}
        result["history"].append({"at": stamp(), "reads": attempts})
        for name in FILES:
            try:
                response = get(ORIGIN + ("" if name == "index.html" else name))
                digest = hashlib.sha256(response.content).hexdigest()
                attempts[name] = {
                    "status": response.status_code,
                    "sha256": digest,
                    "matches": response.status_code == 200 and digest == expected[name],
                }
            except httpx.HTTPError as exc:
                attempts[name] = {"error": type(exc).__name__, "matches": False}
            # A stale index or CDN is retried as a full set. Never combine epochs.
            if not attempts[name]["matches"]:
                break
        else:
            result["status"] = "PASS"
            break
    result["finished"] = stamp()
    return result


def main():
    if sys.argv[1:] == ["manifest"]:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
            print("digests=" + json.dumps(manifest(Path("dist/pages/site"))), file=stream)
        return 0
    if sys.argv[1:] != ["verify"]:
        raise ValueError("Choose manifest or verify")
    expected = json.loads(os.environ["PAGE_DIGESTS"])
    with httpx.Client(
        headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
        timeout=20,
        follow_redirects=False,
    ) as client:
        result = probe(expected, client.get)
    Path("public-check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Public Pages integrity", result["status"])
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
