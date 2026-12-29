"""Run the Legibility UI matrix against the built site. Fixtures never leave loopback."""

import argparse
import hashlib
import json
from functools import partial
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from tools.nexus_browser import Quiet

CLOCK = "2026-12-29T14:00:00Z"
VIEWPORTS = [
    (320, 568),
    (360, 780),
    (390, 844),
    (430, 932),
    (768, 1024),
    (1024, 768),
    (1280, 720),
    (1440, 900),
    (1920, 1080),
    (2560, 1080),
    (844, 390),
    (320, 256),
]


def fixtures():
    """Small time-stable cases, including disagreements absent from the release data."""
    source = "https://example.org/call"
    alt = "https://example.org/second"
    observed = "2026-12-29T12:00:00Z"

    def record(uid, title, **kw):
        fields = {
            "title": title,
            "agency": "Example University",
            "status": "Open",
            "closing": "3 January 2027",
        }
        evidence = {"fields": fields, "declaration": "Open", "url": source}
        return (
            dict(
                id=uid,
                title=title,
                source="simpler-grants",
                url=source,
                kind="grant",
                organizer="Example University",
                location="",
                program="",
                field="",
                series="",
                edition="",
                status="open",
                official=True,
                observed=observed,
                updated=observed,
                expires="2027-01-04T12:00:00Z",
                opens="",
                deadline="2027-01-03",
                evidence=evidence,
                conflicts=[],
                alternatives=[],
                rules={},
            )
            | kw
        )

    rows = [
        record("unknown", "Agricultural Research and Education Fellowship for Emerging Scholars"),
        record(
            "known",
            "Early Career Research Programme",
            rules={
                "degree": {
                    "allow": ["master"],
                    "evidence": "Master's degree required",
                    "exclusive": True,
                }
            },
        ),
        record("restricted", "Invitation to the Research Consortium"),
        record(
            "conflict",
            "International Conference on Research Methods",
            conflicts=["deadline"],
            alternatives=[
                dict(
                    source="ukri",
                    url=alt,
                    observed=observed,
                    evidence={"fields": {"closing": "5 January 2027"}},
                )
            ],
        ),
        record(
            "long-title",
            "Materials and Systems " * 15 + "X" * 190,
            organizer="International Institute of Cross-disciplinary Research " * 4,
        ),
        record("expired", "New Directions in Research", expires="2026-12-28T14:00:00Z"),
        record("unavailable", "Open Science Workshop", status="unavailable"),
        record("archive", "Past Seminar", deadline="2026-12-20", status="closed"),
    ]
    rows[2]["evidence"]["applicant_restriction"] = "By invitation only"
    return dict(
        items=rows,
        generated=observed,
        version=1,
        attribution=[],
        sources={"simpler-grants": {"url": source}, "ukri": {"url": alt, "error": "empty"}},
    )


def assert_fit(page):
    issues = page.evaluate("""() => {
      const issues = [];
      for(const el of document.querySelectorAll(
          'html,body,nav,.entry,.entry button,.entry h3,dialog,#body,#body>*,'+
          'summary,pre,.panelHead,.popover,.actions,.profile,button,footer')){
        if(!el.clientWidth) continue;
        if(el.scrollWidth>el.clientWidth+1) issues.push(el.tagName+'.'+el.className);
      }
      if(panel.open){
        const r=document.getElementById('close').getBoundingClientRect();
        if(r.top<0 || r.bottom>innerHeight || r.right>innerWidth) issues.push('close');
        if(panel.scrollHeight>panel.clientHeight+1) issues.push('double scroll');
      }
      return issues;
    }""")
    assert not issues, (page.viewport_size, issues)


def interactions(page, base):
    title = page.locator(".entry h3 button").nth(12)
    title.evaluate("el=>el.scrollIntoView({block:'center'})")
    title.focus()
    y = page.evaluate("scrollY")
    page.keyboard.press("Enter")
    expect(page.locator("#close")).to_be_focused()
    assert "#opportunity=" in page.url
    url = page.url
    assert page.locator("#body pre").count() == 0
    page.keyboard.press("Shift+Tab")
    expect(page.locator("#body .advanced summary")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator("#close")).to_be_focused()
    page.locator(".field summary").first.focus()
    page.keyboard.press("Space")
    expect(page.locator(".field dl").first).to_be_visible()
    page.eval_on_selector("#body", "el=>el.scrollTop=el.scrollHeight")
    page.mouse.move(1, 1)
    page.mouse.wheel(0, 700)
    page.wait_for_timeout(200)
    assert_fit(page)
    assert page.evaluate("scrollY") == y
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).not_to_be_visible()
    expect(title).to_be_focused()
    assert page.evaluate("scrollY") == y
    page.go_forward()
    expect(page.locator("dialog")).to_be_visible()
    assert page.eval_on_selector("#body", "el=>el.scrollTop") == 0
    page.go_back()
    expect(title).to_be_focused()
    assert page.evaluate("scrollY") == y
    page.goto(url)
    expect(page.locator(".title")).to_have_text(title.text_content())
    page.reload()
    expect(page.locator(".title")).to_be_visible()
    page.click("#close")
    expect(page.locator("dialog")).not_to_be_visible()
    page.goto(base)
    page.wait_for_selector(".entry")
    before = page.inner_text("#count")
    page.focus("#q")
    page.evaluate("""() => {
      q.dispatchEvent(new CompositionEvent('compositionstart'));
      q.value='实习';
      q.dispatchEvent(new InputEvent('input',{isComposing:true}));
    }""")
    assert page.inner_text("#count") == before
    page.evaluate("q.dispatchEvent(new CompositionEvent('compositionend'))")
    assert page.inner_text("#count") != before
    expect(page.locator("#q")).to_be_focused()
    page.click("#toggle")
    page.select_option("#kind", "internship")
    page.click("#lang")
    expect(page.locator("#kind")).to_have_value("internship")
    expect(page.locator("#q")).to_have_value("实习")
    page.click("#reset")
    page.locator("#asof .tip").focus()
    expect(page.locator(".popover")).to_be_visible()
    assert_fit(page)
    page.keyboard.press("Escape")
    expect(page.locator(".popover")).not_to_be_visible()
    page.click(".entry h3 button")
    page.locator(".dates .tip").focus()
    expect(page.locator(".popover")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".popover")).not_to_be_visible()
    expect(page.locator("dialog")).to_be_visible()
    page.click("#close")
    expect(page.locator("dialog")).not_to_be_visible()


def responsive(page, base, name, log):
    page.goto(base)
    page.wait_for_selector(".entry")
    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        assert_fit(page)
        page.click("#toggle")
        assert_fit(page)
        page.click("#toggle")
        page.click(".entry h3 button")
        assert_fit(page)
        page.locator(".advanced summary").click()
        page.wait_for_selector(".advanced pre")
        page.eval_on_selector("#body", "el=>el.scrollTop=el.scrollHeight")
        assert_fit(page)
        page.click("#close")
        expect(page.locator("dialog")).not_to_be_visible()
        log.append([name, width, height])
    page.set_viewport_size(dict(width=1280, height=800))
    interactions(page, base)


def visuals(browser, base, output, log):
    axe = files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf8")
    errors = []
    page = browser.new_page(
        viewport=dict(width=1440, height=900),
        locale="zh-CN",
        timezone_id="Asia/Shanghai",
        reduced_motion="reduce",
        has_touch=True,
    )
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.set_fixed_time(CLOCK)
    page.route("**/api/v1/index.json", lambda r: r.fulfill(json=fixtures()))
    page.add_init_script(axe)

    def capture(key):
        page.mouse.move(1, 1)
        page.wait_for_timeout(260)
        assert_fit(page)
        raw = page.screenshot(path=output / (key + ".png"), animations="disabled")
        result = page.evaluate("""async () => {
          const result=await axe.run({runOnly:{type:"tag",values:[
            "wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}});
          return {version:axe.version,passes:result.passes.map(v=>v.id),
            violations:result.violations, incomplete:result.incomplete.map(v=>v.id)};
        }""")
        log["screens"][key] = hashlib.sha256(raw).hexdigest()
        log["axe"][key] = result
        print(key, [v["id"] for v in result["violations"]], flush=True)

    page.goto(base)
    page.wait_for_selector(".entry")
    capture("home-zh")
    page.click("#toggle")
    page.select_option("#kind", "grant")
    capture("filters")
    page.click("#toggle")
    page.click("#reset")
    page.fill("#q", "Nonexistent")
    capture("empty")
    page.click("#reset")
    page.click("#lang")
    page.wait_for_selector(".entry")
    capture("home-en")
    page.click("#pref")
    capture("profile")
    page.select_option("#profile-degree", "bachelor")
    page.click("#body .primary")
    page.click(".entry .mark")
    page.click("#saved")
    capture("saved")
    page.click("#timeline")
    capture("timeline")
    page.click("#close")
    page.click("#discover")
    page.click("#remember")
    capture("export")
    page.route("**/changes.json", lambda r: r.abort())
    page.locator("#body button.secondary").last.click()
    expect(page.locator("#notice")).to_contain_text("unavailable")
    page.click("#close")
    page.click("#info")
    capture("about")
    page.click("#close")
    page.click("[data-layer=radar]")
    capture("radar")
    page.click("[data-layer=archive]")
    capture("archive")
    page.click("[data-layer=active]")
    for uid in (
        "unknown",
        "known",
        "restricted",
        "conflict",
        "expired",
        "unavailable",
        "long-title",
    ):
        page.click(f'[data-id="{uid}"] h3 button')
        assert not page.locator("pre").count()
        capture(uid)
        if uid == "unknown":
            expect(page.locator(".unknown summary")).to_have_text("8 to check")
            expect(page.locator(".unknown p").first).not_to_be_visible()
            page.locator(".field summary").first.click()
            page.eval_on_selector("#evidence", "el=>el.scrollIntoView()")
            capture("reader")
            page.locator(".advanced summary").click()
            raw = page.locator("pre").inner_text()
            assert json.loads(raw)["evidence"] == fixtures()["items"][0]["evidence"]
            page.locator("pre").evaluate("el=>el.scrollIntoView()")
            capture("advanced-json")
        elif uid == "known":
            expect(page.locator(".mismatch")).to_contain_text("unmet")
            expect(page.locator(".unknown summary")).to_have_text("7 to check")
        elif uid == "restricted":
            expect(page.locator(".risk")).to_contain_text("By invitation only")
        elif uid == "conflict":
            expect(page.locator(".alternative")).to_be_visible()
            page.eval_on_selector("#evidence", "el=>el.scrollIntoView()")
            page.locator(".field summary").last.click()
            expect(page.locator(".field dl").last).to_contain_text("5 January 2027")
            capture("disagreement")
        page.click("#close")
        expect(page.locator("dialog")).not_to_be_visible()
    page.set_viewport_size(dict(width=390, height=844))
    page.evaluate("scrollTo(0,0)")
    capture("mobile-index")
    page.click(".entry h3 button")
    capture("mobile-detail")
    page.tap(".dates .tip")
    expect(page.locator(".popover")).to_be_visible()
    capture("mobile-tip")
    page.click("#close")
    expect(page.locator("dialog")).not_to_be_visible()
    page.click('[data-id="long-title"] h3 button')
    page.set_viewport_size(dict(width=320, height=568))
    capture("mobile-long")
    page.click("#close")
    expect(page.locator("dialog")).not_to_be_visible()
    page.emulate_media(forced_colors="active")
    page.evaluate("scrollTo(0,0)")
    capture("high-contrast")
    page.emulate_media(forced_colors="none")
    page.route("**/api/v1/index.json", lambda r: r.abort())
    page.reload()
    page.wait_for_selector(".empty button")
    capture("error")
    page.route("**/api/v1/index.json", lambda r: r.fulfill(json=fixtures()))
    page.click(".empty button")
    page.wait_for_selector(".entry")
    assert not errors, errors
    page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path, help="Previously reviewed report.json")
    parser.add_argument("--mode", choices=["all", "visual", "layout"], default="all")
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    log = {"time": CLOCK, "screens": {}, "axe": {}, "layouts": [], "engines": {}}
    try:
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory="docs")) as server,
            sync_playwright() as p,
        ):
            Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/"
            if args.mode != "layout":
                with p.chromium.launch() as browser:
                    visuals(browser, base, output, log)
            if args.mode != "visual":
                for engine in (p.chromium, p.firefox, p.webkit):
                    with engine.launch() as browser:
                        log["engines"][engine.name] = browser.version
                        for lang in ("zh-CN", "en"):
                            page = browser.new_page(locale=lang)
                            page.clock.set_fixed_time(CLOCK)
                            page.set_default_timeout(6000)
                            errors = []
                            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                            responsive(page, base, engine.name + "-" + lang, log["layouts"])
                            assert not errors, errors
                            page.close()
                            print(engine.name, lang, "PASS", flush=True)
            server.shutdown()
    finally:
        (output / "report.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf8"
        )
    if args.compare:
        previous = json.loads(args.compare.read_bytes())["screens"]
        changed = [
            k
            for k in previous.keys() | log["screens"].keys()
            if previous.get(k) != log["screens"].get(k)
        ]
        assert previous and not changed, changed
    assert not any(v["violations"] for v in log["axe"].values())


if __name__ == "__main__":
    main()
