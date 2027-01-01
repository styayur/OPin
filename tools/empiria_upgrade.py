"""Check a local v0.10.0 to v0.10.1 upgrade on one origin and browser profile.

Usage: python -m tools.empiria_upgrade OLD_SITE NEW_SITE FRESH_OUTPUT
Both trees must be trusted builds. Only temporary copies are served and modified.
"""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from tools.empiria_browser import PRIVATE, capture, close, download, fill_profile, origin

SUPPLEMENT = "data/opportunities.json"


def install(src, site, modified):
    # Archives can extract with identical timestamps. Make HTTP revalidation deterministic
    # and allow the browser to reuse a fresh cached document on the second visit.
    shutil.copytree(src, site, dirs_exist_ok=True)
    for file in [
        "index.html",
        SUPPLEMENT,
        "api/v1/index.json",
        "api/v1/semantics.json",
        "api/v1/terms.json",
        "assets/nexus.js",
        "assets/nexus.css",
        "assets/cognition.js",
    ]:
        os.utime(site / file, (modified, modified))


def load(site):
    index = (site / "api/v1/index.json").read_bytes()
    data = json.loads(index)
    rows = {r["id"]: r for r in data["items"]}
    assert len(rows) == len(data["items"])
    legacy = {f.parent.name for f in (site / "opportunity").glob("*/index.html")}
    return (
        rows,
        legacy,
        dict(
            generated=data["generated"],
            index_sha256=hashlib.sha256(index).hexdigest(),
            script_sha256=hashlib.sha256((site / "assets/nexus.js").read_bytes()).hexdigest(),
            records=len(rows),
            static_details=len(legacy),
        ),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ["old", "new", "output"]:
        cli.add_argument(k, type=Path)
    args = cli.parse_args()
    if any(args.output.resolve().is_relative_to(p.resolve()) for p in [args.old, args.new]):
        cli.error("Keep the evidence outside the snapshots")
    log = dict(utc=datetime.now(UTC).isoformat(), screens={}, capture_screens=True, errors=[])
    records, legacy, log["old"] = load(args.old)
    newer, static, log["new"] = load(args.new)
    log["missing_ids"] = sorted(set(records) - set(newer))
    log["missing_static_details"] = sorted(legacy - static)
    assert not log["missing_ids"] and not log["missing_static_details"]
    args.output.mkdir(parents=True)
    uid = "amgen-4a8cb4ba67e9d1a0"
    log["shared"] = uid
    with tempfile.TemporaryDirectory() as d:
        site = Path(d) / "site"
        now = time.time()
        install(args.old, site, now - 86400)
        with origin(False, site) as base, sync_playwright() as op, op.chromium.launch() as b:
            log["chromium"] = b.version
            page = b.new_page(locale="en", viewport={"width": 1280, "height": 900})
            page.set_default_timeout(12000)
            page.on("pageerror", lambda exc: log["errors"].append(str(exc)))
            page.on(
                "console", lambda m: log["errors"].append(m.text) if m.type == "error" else None
            )
            requests = []
            page.on("request", lambda r: requests.append((r.url, r.post_data)))
            page.clock.set_fixed_time(log["old"]["generated"])
            page.goto(base)
            page.wait_for_selector(".entry")
            expect(page.locator("footer a").last).to_contain_text("OPin 0.10.0")
            page.fill("#q", "research")
            page.click("#remember")
            close(page)
            page.click("#reset")
            fill_profile(
                page,
                dict(
                    degree="bachelor",
                    applicant="individual",
                    age=22,
                    discipline=PRIVATE,
                    nationality="CN",
                ),
            )
            with page.expect_response(base + SUPPLEMENT) as primed:
                page.goto(base + "#opportunity=" + uid)
            log["primed_details_version"] = primed.value.json()["dataset_version"]
            page.click(".actions .save")
            expect(page.locator(".actions .save")).to_have_attribute("aria-pressed", "true")
            state = page.evaluate("JSON.stringify(localStorage)")
            assert PRIVATE in state and uid in state and "research" in state
            page.goto("about:blank")
            install(args.new, site, now - 60)
            log["expected_details_version"] = json.loads((args.new / SUPPLEMENT).read_bytes())[
                "dataset_version"
            ]
            assert log["primed_details_version"] != log["expected_details_version"], (
                "The two snapshots must have different supplementary data versions"
            )
            page.clock.set_fixed_time(log["new"]["generated"])
            with page.expect_response(base + SUPPLEMENT) as visit:
                page.goto(base + "#opportunity=" + uid)
            log["first_visit_details_version"] = visit.value.json()["dataset_version"]
            expect(page.locator("#noticeTitle")).to_have_text(newer[uid]["title"])
            log["old_shell_cached"] = page.locator("#build").count() == 0
            if log["old_shell_cached"]:
                expect(page.locator("footer a").last).to_contain_text("OPin 0.10.0")
                expect(page.locator(".actions .save")).to_have_attribute("aria-pressed", "true")
                log["before_reload"] = page.locator("[data-layer=active] small").inner_text()
                expect(page.locator(".verdict")).to_be_visible()
                log["old_reader_incomplete"] = (
                    "Additional details unavailable" in page.locator("#body").inner_text()
                )
                capture(page, args.output, log, "before-reload")
            with page.expect_response(base + SUPPLEMENT) as event:
                page.reload()
            snapshot_response = event.value
            assert snapshot_response.ok
            log["details_version"] = snapshot_response.json()["dataset_version"]
            expect(page.locator(".verdict")).to_be_visible()
            if log["details_version"] != log["expected_details_version"]:
                expect(page.locator("#body")).to_contain_text("Additional details unavailable")
            log["reloaded_incomplete"] = (
                "Additional details unavailable" in page.locator("#body").inner_text()
            )
            capture(page, args.output, log, "after-reload")
            expect(page.locator("#build")).to_contain_text("OPin 0.10.1")
            expect(page.locator("#noticeTitle")).to_have_text(newer[uid]["title"])
            expect(page.locator(".actions .save")).to_have_attribute("aria-pressed", "true")
            assert json.loads(page.evaluate("JSON.stringify(localStorage)")) == json.loads(state)
            log["saved_state_unchanged"] = True
            close(page)
            page.click("#saved")
            page.click("#timeline")
            expect(page.locator("#body")).to_contain_text(newer[uid]["title"])
            capture(page, args.output, log, "timeline")
            close(page)
            page.click("#manage")
            page.locator(".savedSearch button").first.click()
            expect(page.locator("#q")).to_have_value("research")
            results = download(page)
            assert results and PRIVATE not in json.dumps(results)
            log["search_results"] = len(results)
            page.click("#pref")
            expect(page.locator("#profile-degree")).to_have_value("bachelor")
            expect(page.locator("#profile-age")).to_have_value("22")
            expect(page.locator("#profile-discipline")).to_have_value(PRIVATE)
            expect(page.locator("#profile-target_degree")).to_have_value("")
            page.once("dialog", lambda m: m.accept())
            page.get_by_role("button", name="Delete local profile").click()
            state2 = json.loads(page.evaluate("JSON.stringify(localStorage)"))
            assert "opin.nexus.profile" not in state2 and state2 == {
                k: v for k, v in json.loads(state).items() if k != "opin.nexus.profile"
            }
            log["profile_deleted_only"] = True
            assert all(
                url.startswith(base) and PRIVATE not in url and not post for url, post in requests
            )
            log["requests_same_origin"] = len(requests)
            assert not log["errors"], log["errors"]
            log["state_check"] = "PASS"
            successful = (
                not log["reloaded_incomplete"]
                and log["details_version"] == log["expected_details_version"]
            )
            log["status"] = "PASS" if successful else "FAIL"
            log["end"] = datetime.now(UTC).isoformat()
    (args.output / "report.json").write_text(
        json.dumps(log, ensure_ascii=False, indent=2), encoding="utf8"
    )
    assert successful, "Reloaded detail data is stale"


if __name__ == "__main__":
    main()
