"""Run with Playwright Chromium installed. Serve only the local static export."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_compass(page):
    page.click("#compass summary")
    page.locator("#compass select").first.select_option("no")
    page.select_option("#sort", "match")
    assert page.locator(".match:visible").count() > 0
    assert page.locator('.match[data-result="INDETERMINATE"]:visible').count() > 0
    saved = page.evaluate("JSON.parse(localStorage.getItem('opin.profile')).answers")
    assert saved["full-time throughout"] == "no"
    assert "throughout" not in page.url
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    with page.expect_download() as download:
        page.click("#exportProfile")
    page.click("#advanced summary")
    page.check("#verifiedOnly")
    assert not page.locator('.card[data-confirmed="0"]:visible').count()
    page.click("#remember")
    page.uncheck("#verifiedOnly")
    page.click("#restore")
    assert page.is_checked("#verifiedOnly")
    page.click("#forget")
    assert page.evaluate("localStorage.getItem('opin.profile')") is None
    assert page.evaluate("localStorage.getItem('opin.search')") is None
    page.set_input_files("#importProfile", download.value.path())
    zh = page.locator("html").get_attribute("lang") == "zh-CN"
    expect(page.locator("#compass output")).to_have_text("导入成功" if zh else "Imported")
    assert page.locator("#compass select").first.input_value() == "no"
    page.set_input_files(
        "#importProfile",
        {
            "name": "bad.json",
            "mimeType": "application/json",
            "buffer": b'{"version":1,"answers":{"__proto__":"yes"}}',
        },
    )
    expect(page.locator("#compass output")).to_have_text("文件格式错误" if zh else "Invalid file")
    assert page.locator("#compass select").first.input_value() == "no"
    page.click("#forget")
    page.goto(base + "classic.html")


out = Path("data/private/screens")
out.mkdir(parents=True, exist_ok=True)
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory="docs"))
Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}/"
with sync_playwright() as engine:
    browser = engine.chromium.launch()
    print(browser.version)
    for width in (360, 768, 1280, 1920):
        for language in ("en", "zh-CN"):
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 900}, locale=language)
                errors = []
                page.on("pageerror", errors.append)
                page.goto(base + "classic.html")
                page.select_option("#theme", theme)
                name = f"{width}-{language}-{theme}"
                page.screenshot(path=out / (name + ".png"))
                assert page.evaluate("document.body.scrollWidth<=innerWidth"), name
                assert page.locator(".card:visible").count()
                assert page.evaluate("document.documentElement.lang") == language
                if width == 360 and theme == "light":
                    check_compass(page)
                if width == 360 and language == "zh-CN" and theme == "dark":
                    page.locator(".card:visible .save").first.click()
                    page.reload()
                    page.click("#saved")
                    assert page.locator(".card:visible").count() == 1
                    page.click(".actions summary")
                    with page.expect_download() as download:
                        page.click("#download")
                    page.locator(".card:visible .save").first.click()
                    assert page.is_visible("#empty")
                    page.set_input_files("#upload", download.value.path())
                    page.wait_for_selector(".card:visible")
                    page.click("#grid")
                    assert page.locator("#results.grid").count() == 1
                    page.click("#reset")
                    page.fill("#q", "NO_RESULT_123")
                    assert page.is_visible("#empty")
                    page.fill("#q", "征")
                    page.select_option("#status", "open")
                    page.select_option("#category", "literature")
                    page.reload()
                    assert page.locator(".card:visible").count()
                    assert page.input_value("#q") == "征"
                    page.select_option("#sort", "title")
                    page.select_option("#sort", "deadline")
                    dates = page.locator(".card:visible").evaluate_all(
                        "a=>a.map(c=>c.dataset.deadline)"
                    )
                    assert dates == sorted(dates)
                    page.locator(".card:visible h3 a").first.click()
                    page.locator("summary").focus()
                    page.keyboard.press("Enter")
                    assert page.is_visible(".warnings")
                    assert page.evaluate("document.body.scrollWidth<=innerWidth")
                    page.screenshot(path=out / "evidence.png", full_page=True)
                    for href in ["feed.xml", "calendar.ics", "data/opportunities.json"]:
                        url = page.locator(f'footer a[href$="{href}"]').first.evaluate("e=>e.href")
                        assert page.request.get(url).ok
                    for href in ["method.html", "open.html", "categories.html", "index.html"]:
                        page.locator(f'nav a[href$="{href}"]').click()
                        page.wait_for_url(base + href + "*", wait_until="load")
                        page.locator("body").wait_for()
                        assert page.evaluate("document.body.scrollWidth<=innerWidth"), href
                    retired = page.request.get(base + "data/retired.json").json()[0]
                    page.evaluate(
                        "id=>localStorage.setItem('opin.saved',JSON.stringify([[id,'open']]))",
                        retired,
                    )
                    page.goto(base + "classic.html?saved=1")
                    page.get_by_text("移除收藏", exact=True).click()
                    assert page.evaluate("localStorage.getItem('opin.saved')") == "[]"
                    page.goto(base + "opportunity/" + retired + "/")
                    assert "Withdrawn" in page.locator("h1").inner_text()
                assert not errors, errors
                page.close()
                print(name, "PASS", flush=True)
    browser.close()
server.shutdown()
