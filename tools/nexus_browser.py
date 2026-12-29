"""Read the built portal over loopback in each Playwright engine."""

import json
import xml.etree.ElementTree as ET
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(page, base, output, name):
    errors = []
    requests = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.set_default_timeout(10000)
    page.clock.set_fixed_time("2026-12-29T14:00:00Z")
    page.goto(base)
    page.wait_for_selector(".entry")
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.screenshot(path=output / (name + ".png"))
    page.click(".entry .mark")
    page.reload()
    page.wait_for_selector(".entry")
    page.click("#saved")
    expect(page.locator(".entry")).to_have_count(1)
    page.click("#timeline")
    expect(page.locator("#body button").first).to_be_visible()
    page.click("#close")
    page.click("#discover")
    page.fill("#q", "实习")
    assert page.locator(".entry h3").count() > 0
    assert all(
        "International Conference" not in s for s in page.locator(".entry h3").all_text_contents()
    )
    page.click("#toggle")
    page.select_option("#kind", "conference")
    expect(page.locator(".entry")).to_have_count(0)
    page.select_option("#kind", "")
    page.wait_for_selector(".entry")
    page.click("#remember")
    page.click("#close")
    page.click("#reset")
    page.click("#manage")
    page.locator("#body .bar button").first.click()
    assert page.input_value("#q") == "实习"
    page.click("#pref")
    page.fill("#profile-age", "23")
    page.fill("#profile-discipline", "PrivateExample")
    page.select_option("#profile-degree", "bachelor")
    page.click("#body .primary")
    page.check("#cn")
    page.click("#manage")
    with page.expect_download() as updates:
        page.locator("#body button.secondary").last.click()
    diff = updates.value.path().read_bytes()
    assert b"PrivateExample" not in diff and json.loads(diff)["scope"] == "filtered"
    page.click("#close")
    page.locator(".entry h3 button").first.click()
    expect(page.locator("#body .field").first).to_be_visible()
    expect(page.locator("#body .advanced")).not_to_have_attribute("open", "")
    expect(page.locator("#body pre")).to_have_count(0)
    page.locator("#body .field summary").first.click()
    expect(page.locator("#body .field dl").first).to_be_visible()
    assert page.evaluate("panel.scrollWidth<=panel.clientWidth+1")
    page.click("#close")
    page.click("#reset")
    page.click("[data-layer=archive]")
    page.wait_for_selector(".archive")
    page.click("[data-layer=active]")
    page.click("#manage")
    for extension in ["xml", "ics", "json"]:
        label = {"xml": "RSS", "ics": "ICS", "json": "JSON"}[extension]
        with page.expect_download() as event:
            page.get_by_role("button", name=label, exact=True).click()
        raw = event.value.path().read_bytes()
        assert b"PrivateExample" not in raw
        if extension == "xml":
            assert ET.fromstring(raw).find("channel/item") is not None  # noqa: S314
        if extension == "ics":
            assert raw.startswith(b"BEGIN:VCALENDAR\r\n") and raw.endswith(b"END:VCALENDAR\r\n")
            assert max(map(len, raw.splitlines())) <= 75
        if extension == "json":
            assert json.loads(raw)["items"]
    page.click("#close")
    page.click("#lang")
    page.wait_for_selector(".entry")
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    assert not errors, errors
    assert all(r.startswith(base) and "PrivateExample" not in r for r in requests), requests


def main():
    output = Path("dist/legibility/evidence/browser")
    output.mkdir(parents=True, exist_ok=True)
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory="docs")) as server,
        sync_playwright() as p,
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"
        for engine in (p.chromium, p.firefox, p.webkit):
            browser = engine.launch()
            for width, lang in [(360, "zh-CN"), (1280, "en")]:
                name = f"{engine.name}-{width}"
                page = browser.new_page(viewport={"width": width, "height": 840}, locale=lang)
                check(page, base, output, name)
                print(name, browser.version, "PASS", flush=True)
                page.close()
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
