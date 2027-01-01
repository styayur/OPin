"""Exercise an unmodified OPin build in new anonymous browser contexts.

Run on loopback unless --production is explicit. The public-site mode never alters the
clock or intercepts responses. Only fresh browser storage receives a synthetic profile.
The report contains counts, IDs, checksums and screenshots, no exported profile.
"""

import argparse
import base64
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from crawler.actionability import STRICT, coverage, grouped
from crawler.nexus import Index
from tools.cognition_browser import download, fill_profile, filters_fit
from tools.legibility import assert_fit
from tools.nexus_browser import Quiet

PUBLIC = "https://styayur.github.io/OPin/"
PRIVATE = "LocalAnswerCheck42"


@contextmanager
def origin(production, site):
    if production:
        yield PUBLIC
        return
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=site)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


def capture(page, out, log, name):
    page.mouse.move(1, 1)
    page.wait_for_timeout(180)
    assert_fit(page)
    if not log["capture_screens"]:
        return
    path = out / (name + ".png")
    content = page.screenshot(path=path, animations="disabled")
    log["screens"][path.name] = hashlib.sha256(content).hexdigest()


def count(page, selector="#count"):
    return int(re.sub(r"[^0-9]", "", page.inner_text(selector)))


def close(page):
    page.keyboard.press("Escape")
    expect(page.locator("#panel")).not_to_be_visible()


def verify_resources(page, raw, log, target):
    resources = ["health.json", "feed.xml", "calendar.ics", "openapi.json"]
    if target:
        resources.append("actionability.json")
    for resource in resources:
        path = "api/v1/" + resource
        # DevTools may decode text/calendar as Windows-1252 when charset is absent.
        # Hash the actual browser fetch bytes, including CRLF and UTF-8 characters.
        with page.expect_response(log["origin"] + path) as event:
            encoded = page.evaluate(
                """async path=>{
                  const response=await fetch(path,{cache:'no-cache'});
                  const body=await response.blob();
                  return new Promise((resolve,reject)=>{
                    const reader=new FileReader();
                    reader.onerror=()=>reject(reader.error);
                    reader.onload=()=>resolve(reader.result.split(',').pop());
                    reader.readAsDataURL(body);
                  });
                }""",
                path,
            )
        response = event.value
        assert response.ok, (resource, response.status)
        raw[path] = base64.b64decode(encoded, validate=True)
    assert ET.fromstring(raw["api/v1/feed.xml"]).find("channel") is not None  # noqa: S314
    assert raw["api/v1/calendar.ics"].startswith(b"BEGIN:VCALENDAR\r\n")
    assert raw["api/v1/calendar.ics"].decode("utf-8").endswith("END:VCALENDAR\r\n")
    spec = json.loads(raw["api/v1/openapi.json"])
    assert spec["openapi"].startswith("3.") and spec["paths"]
    for path in ("index.json", "terms.json", "semantics.json"):
        assert json.loads(raw["api/v1/" + path])
    index = Index.model_validate_json(raw["api/v1/index.json"])
    semantics = json.loads(raw["api/v1/semantics.json"])
    health = json.loads(raw["api/v1/health.json"])
    assert index.generated == semantics["generated"] == health["generated"]
    assert set(semantics["items"]) == {row.id for row in index.items}
    assert all(index.sources[k]["health"] == v for k, v in health["sources"].items())
    if target:
        published = json.loads(raw["api/v1/actionability.json"])
        computed = grouped(index, semantics, datetime.fromisoformat(index.generated))
        assert published["snapshot"] == index.generated
        assert published["totals"] == computed["totals"]
        log["snapshot_totals"] = published["totals"]
    log["generated"] = index.generated
    log["sha256"] = {name: hashlib.sha256(body).hexdigest() for name, body in raw.items()}
    return index, semantics["items"]


def verify_filters(page, index, semantics, log, target):
    # Feed the very bytes used in the browser into the independent Python evaluator.
    at = datetime.fromisoformat(page.evaluate("new Date().toISOString()"))
    report = {r.id: coverage(r, semantics[r.id], at) for r in index.items}
    counts = {
        key: count(page, f"[data-layer={key}] small")
        for key in ("verified", "radar", "archive", "active")
    }
    for key in ("verified", "radar", "archive"):
        assert counts[key] == sum(item["layer"] == key for item in report.values()), key
    assert counts["active"] == counts["verified"] + counts["radar"]
    log.update(evaluated_at=at.isoformat(), counts=counts, filters={})
    page.click("#toggle")
    page.click("#conditions summary")
    active = {key for key in report if report[key]["layer"] != "archive"}
    page.uncheck("#keep")
    for field, value, flag in [
        ("individual", "", "explicit_individual"),
        ("audience", "bachelor", "undergraduate_path"),
        ("students", "international", "international_path"),
    ]:
        if field == "individual":
            page.check("#individual")
        else:
            page.select_option("#" + field, value)
        expected = {key for key in active if report[key][flag]}
        actual = {row["id"] for row in download(page)}
        assert actual == expected, (flag, actual ^ expected)
        log["filters"][flag] = len(actual)
        if field == "individual":
            page.uncheck("#individual")
        else:
            page.select_option("#" + field, "")
    page.check("#keep")
    if target:
        for key in sorted(STRICT):
            page.check("#" + key)
            expected = {uid for uid in active if report[uid][key]}
            actual = {row["id"] for row in download(page)}
            assert actual == expected, (key, actual ^ expected)
            assert count(page) == len(expected)
            log["filters"][key] = len(actual)
            page.uncheck("#" + key)
        page.check("#actionable")
        page.uncheck("#keep")
        page.check("#individual")
        page.select_option("#audience", "bachelor")
        actual = {r["id"] for r in download(page)}
        expected = {
            uid
            for uid in active
            if report[uid]["verified_personal_actionable"] and report[uid]["undergraduate_path"]
        }
        assert expected == actual
        log["filters"]["personal_actionable_undergraduate"] = len(actual)
        page.click("#reset")
    for value in ("engineering", "marine", "ocean"):
        page.select_option("#discipline", value)
        retained = count(page)
        page.uncheck("#keep")
        strict = count(page)
        assert strict <= retained
        log["filters"][value] = {"retained": retained, "strict": strict}
        page.click("#reset")
    page.click("#toggle")
    return report


def verify_details(page, index, report, semantics, log, out, target):
    records = {r.id: r for r in index.items}
    checked = {}
    cases = [
        "unknown",
        "conflict",
        "actionable",
        "verified_personal_actionable",
        "undergraduate_path",
        "international_path",
        "cost",
        "funding_evidence",
        "materials",
        "apply",
        "organization_only",
        "timed_deadline",
    ]
    seen = set()
    for case in cases:
        if case == "timed_deadline":
            ids = [
                key
                for key, row in records.items()
                if report[key]["verified_open"] and len(row.deadline or "") > 10
            ]
        else:
            ids = [uid for uid, item in report.items() if item[case] and item["layer"] != "archive"]
        if not ids:
            checked[case] = {"status": "NOT_APPLICABLE", "available": 0}
            continue
        uid = max(
            ids,
            key=lambda key: (
                case == "unknown" and not semantics[key]["required"],
                report[key]["verified_open"],
                report[key]["level"],
                report[key]["materials"],
            ),
        )
        checked[case] = dict(id=uid, available=len(ids), status="PASS")
        if uid in seen:
            continue
        seen.add(uid)
        page.goto(log["origin"] + "#opportunity=" + uid)
        page.wait_for_selector(".verdict")
        item = report[uid]
        expect(page.locator("#panelTitle ." + item["layer"])).to_be_visible()
        deadline = records[uid].deadline
        if deadline:
            expect(page.locator(".dates strong")).to_contain_text(deadline[:4])
            if len(deadline) > 10:
                expect(page.locator(".dates")).to_contain_text(deadline[11:16])
                expect(page.locator(".dates")).to_contain_text("UTC")
        if item["unknown"] and not semantics[uid]["required"]:
            expect(page.locator(".verdict")).to_have_text("Insufficient information")
        if item["conflict"]:
            expect(page.locator(".verdict")).to_have_text("Conflicting requirements")
        if item["materials"]:
            expect(page.locator(".materials")).to_be_visible()
        if item["cost"] or item["funding_evidence"]:
            expect(page.locator(".money")).to_be_visible()
        if target:
            if item["apply"] and item["verified_open"]:
                link = page.locator(".actions .apply")
                expect(link).to_be_visible()
                assert link.get_attribute("href") in {
                    f["value"] for f in semantics[uid]["facts"] if f["field"] == "apply_url"
                }
                assert "noreferrer" in link.get_attribute("rel")
            else:
                expect(page.locator(".actions .apply")).to_have_count(0)
            if item["actionable"]:
                expect(page.locator(".evidenceSummary")).to_contain_text("Actionable")
                paths = page.locator(".checks dd[data-path] .tracePath code").all_text_contents()
                assert paths
                for path in paths:
                    proof = semantics[uid]
                    for part in path.split("."):
                        proof = proof[int(part) if part.isnumeric() else part]
                    assert isinstance(proof, str) and proof
                log.setdefault("verified_locators", {})[uid] = len(paths)
            if item["explicit_individual"]:
                expect(page.locator(".evidenceSummary")).to_contain_text("Individual applicants")
            if item["undergraduate_path"]:
                expect(page.locator(".evidenceSummary")).to_contain_text("Undergraduate route")
            if item["organization_only"]:
                expect(page.locator("#body")).to_contain_text("No individual applications")
        if len(seen) <= 6:
            capture(page, out, log, "notice-" + case)
            if page.locator("section.materials").count():
                page.eval_on_selector("section.money", "el=>el.scrollIntoView()")
                capture(page, out, log, "documents-" + case)
        page.locator("#evidence .field summary").first.click()
        expect(page.locator("#evidence .field dl").first).to_be_visible()
        expect(page.locator(".advanced pre")).to_have_count(0)
        close(page)
    log["notices"] = checked


def verify_legacy(page, index, log):
    """Use a pre-Empiria shared ID retained in both the index and the static archive."""
    uid = "amgen-4a8cb4ba67e9d1a0"
    row = next(r for r in index.items if r.id == uid)
    page.goto(log["origin"] + "#opportunity=" + uid)
    expect(page.locator("#noticeTitle")).to_have_text(row.title)
    archive = log["origin"] + "opportunity/" + uid + "/"
    assets = []
    page.on("response", assets.append)
    with page.expect_response(archive) as navigation:
        page.locator(f'#body a[href="{archive}"]').click()
    assert navigation.value.ok
    # The title and archive ID can arrive before the style and deferred scripts.
    # Returning home too early cancels these requests on a cold connection.
    page.wait_for_url(archive, wait_until="load")
    page.remove_listener("response", assets.append)
    delivered = {}
    for response in assets:
        path = response.url.removeprefix(log["origin"]).partition("?")[0]
        if path in {"assets/style.css", "assets/locale.js", "assets/app.js"}:
            assert response.ok and response.finished() is None
            delivered[path] = response.status
    assert set(delivered) == {"assets/style.css", "assets/locale.js", "assets/app.js"}
    log["archive_assets"] = delivered
    expect(page.locator("h1")).to_have_text(row.title)
    expect(page.locator(f'[data-id="{uid}"]')).to_be_visible()
    log["historical_share_and_archive"] = uid


def inspect(browser, base, out, log, version):
    target = version != "0.10.0"
    network = log["network"] = []
    errors = log["errors"] = []
    raw = {}
    requests = []
    with browser.new_context(
        viewport={"width": 1440, "height": 900},
        has_touch=True,
        service_workers="block",
        locale="en",
        reduced_motion="reduce",
        extra_http_headers={"Cache-Control": "no-cache"},
    ) as context:
        assert not context.cookies()
        page = context.new_page()
        page.set_default_timeout(18000)
        page.on("request", lambda req: requests.append((req.url, req.post_data)))
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on(
            "requestfailed",
            lambda req: errors.append([req.failure, req.url.removeprefix(base).partition("?")[0]]),
        )
        responses = []
        page.on("response", responses.append)
        page.goto(base)
        page.wait_for_selector(".entry")
        expect(page.locator("#availability")).to_be_hidden()
        version_label = page.locator("#build" if target else "footer a").last.inner_text()
        log["version_label"] = version_label
        assert ("OPin " + version + " ") in version_label
        for response in responses[:]:
            path = response.url.removeprefix(base)
            network.append(
                dict(path=path, status=response.status, cache=response.headers.get("cache-control"))
            )
            assert response.ok and response.url.startswith(base), path
            raw[path] = response.body()
        for name in ("nexus.css", "cognition.js", "nexus.js"):
            assert "assets/" + name + "?v=" + version in raw
        index, semantics = verify_resources(page, raw, log, target)
        capture(page, out, log, "home-en")
        report = verify_filters(page, index, semantics, log, target)
        verify_details(page, index, report, semantics, log, out, target)
        verify_legacy(page, index, log)
        page.goto(base)
        page.wait_for_selector(".entry")
        for query in ("research", "实习", "工程", "marine"):
            page.fill("#q", query)
            n = count(page)
            if query in ("research", "实习"):
                assert n > 0
            log.setdefault("queries", {})[query] = n
        page.click("#reset")
        page.click("[data-layer=verified]")
        assert count(page) == log["counts"]["verified"]
        page.click("[data-layer=active]")
        for i in range(2):
            page.locator(".pick").nth(i).click()
        page.click("#compare")
        expect(page.locator(".chosen .cell")).to_have_count(2)
        close(page)
        expect(page.locator("#compare")).to_be_focused()
        page.locator(".entry .mark").first.click()
        saved = page.locator(".entry").first.get_attribute("data-id")
        page.fill("#q", "research")
        page.click("#remember")
        close(page)
        page.click("#reset")
        fill_profile(page, {"degree": "bachelor", "applicant": "individual", "discipline": PRIVATE})
        page.reload()
        page.wait_for_selector(".entry")
        assert count(page) == log["counts"]["active"]
        assert PRIVATE in page.evaluate("localStorage.getItem('opin.nexus.profile')")
        assert PRIVATE not in json.dumps(download(page))
        page.click("#pref")
        expect(page.locator("#profile-discipline")).to_have_value(PRIVATE)
        page.once("dialog", lambda prompt: prompt.accept())
        page.get_by_role("button", name="Delete local profile").click()
        assert page.evaluate("localStorage.getItem('opin.nexus.profile')") is None
        page.click("#saved")
        expect(page.locator(".entry")).to_have_attribute("data-id", saved)
        page.click("#timeline")
        expect(page.locator("#body button").first).to_be_visible()
        close(page)
        page.click("#manage")
        page.locator(".savedSearch button").first.click()
        expect(page.locator("#q")).to_have_value("research")
        page.click("#reset")
        page.click("#info")
        expect(page.locator(".issues").last).to_be_visible()
        close(page)
        page.set_viewport_size({"width": 360, "height": 780})
        page.click("#lang")
        page.wait_for_selector(".entry")
        expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
        capture(page, out, log, "home-zh-mobile")
        page.tap("#toggle")
        filters_fit(page)
        if target:
            page.tap("#actionable")
            page.eval_on_selector("#proofFilters", "el=>el.scrollIntoView()")
            capture(page, out, log, "evidence-zh-mobile")
            page.tap("#actionable")
        page.tap("#toggle")
        page.locator(".entry h3 button").first.tap()
        expect(page.locator("#panel")).to_be_visible()
        capture(page, out, log, "detail-zh-mobile")
        log["mobile"] = page.evaluate("""()=>({
          viewport:innerWidth, height:innerHeight, panelHeight:panel.clientHeight,
          dialog:document.getElementById('panel').getBoundingClientRect().width
        })""")
        close(page)
        log["local_profile_saved_and_deleted"] = True
        log["requests"] = len(requests)
        assert all(
            url.startswith(base) and PRIVATE not in url and not body for url, body in requests
        )
        assert not errors, errors
        assert log["mobile"]["dialog"] >= log["mobile"]["viewport"] - 1
        assert log["mobile"]["panelHeight"] >= log["mobile"]["height"] - 1
        if target:
            assert log["filters"]["actionable"] > 0, "No live actionable record"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--production", action="store_true")
    p.add_argument("--site", type=Path, default=Path("docs"))
    p.add_argument("--baseline", action="store_true", help="Explicit Cognition baseline only")
    p.add_argument(
        "--engine", choices=["chromium", "firefox", "webkit", "chrome"], default="chromium"
    )
    p.add_argument("--webkit-path", type=Path, help="WebKit launcher with local runtime libraries")
    p.add_argument(
        "--no-screenshots",
        action="store_true",
        help="Separate console checks from Playwright screenshot CSS injection in WebKit",
    )
    args = p.parse_args()
    if args.output.resolve().is_relative_to(args.site.resolve()):
        p.error("Keep evidence outside the public site")
    args.output.mkdir(parents=True, exist_ok=False)
    report = dict(
        status="FAIL",
        at=datetime.now(UTC).isoformat(),
        screens={},
        production=args.production,
        baseline=args.baseline,
        engine=args.engine,
        capture_screens=not args.no_screenshots,
    )
    try:
        with origin(args.production, args.site) as base, sync_playwright() as pw:
            report["origin"] = base
            opts = {}
            if args.engine == "webkit" and args.webkit_path:
                opts["executable_path"] = str(args.webkit_path.resolve())
            engine = pw.chromium if args.engine == "chrome" else getattr(pw, args.engine)
            if args.engine == "chrome":
                opts["channel"] = "chrome"
            with engine.launch(**opts) as browser:
                report["engine_version"] = browser.version
                inspect(browser, base, args.output, report, "0.10.0" if args.baseline else "0.10.1")
                report["status"] = "PASS"
    finally:
        report["end"] = datetime.now(UTC).isoformat()
        (args.output / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    main()
