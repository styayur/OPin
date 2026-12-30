"""Check Cognition over loopback. Synthetic cases only exist in intercepted responses.

Run with Playwright, installed engines and axe-playwright-python. For the previous layout,
keyboard, history, IME, export, and visual checks add --legacy. Use --zoom for actual
Chromium tab zoom and --chrome where a system Chrome installation is available.
"""

import argparse
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from functools import partial
from http.server import ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from tools import legibility
from tools.nexus_browser import Quiet, check

REGION = "SyntheticSubject42"

# Independent spot checks of the named notices, 29 December 2026. These are
# observations for scenario review only. Never import them into the live index.
SPOT_CHECKS = {
    "A": (
        "oist-00ee570879acc8e3",
        "https://www.oist.jp/admissions/research-internship/apply-research-internship",
        "Selection Schedule, Fall 2027",
        "The internship window starts in October 2027. It does not overlap the June to "
        "September availability used here. Applicants still enrolled need home approval.",
    ),
    "B": (
        "drivendata-4e0e7da8b7f28ba8",
        "https://www.drivendata.org/competitions/57/nepal-earthquake/",
        "Competition rules, registration and eligibility",
        "Individual or team registration is possible. This is an earthquake prediction "
        "exercise. International materials engineering eligibility remains unconfirmed.",
    ),
    "C": (
        "nlnet-e4c3eba90cd9b30f",
        "https://nlnet.nl/funding/faq/",
        "Applicant types and improvements to existing software",
        "Individuals may apply. Improvements to existing projects are in scope. Pure "
        "maintenance is excluded. Verify fund-specific conditions and proposal scope.",
    ),
    "D": (
        "simpler-grants-ef2139731bbdbdd7",
        "https://www.nsf.gov/funding/opportunities/s-stem-nsf-scholarships-science-"
        "technology-engineering-mathematics/nsf25-514/solicitation",
        "NSF 25-514, Eligibility Information",
        "Institutions apply for S-STEM funding. This solicitation cannot establish direct "
        "international student application or a language test waiver.",
    ),
    "E": (
        "erasmus-mundus-a4b951700cbe6d30",
        "https://erasmus-plus.ec.europa.eu/opportunities/individuals/students/"
        "erasmus-mundus-joint-masters",
        "What you need and when to apply",
        "The programme has degree, final-year and recognised equivalency paths. A blank "
        "profile establishes none. The joint master sets its own application terms.",
    ),
}


def fixtures():
    data = legibility.fixtures()
    rows = data["items"]
    tags = {
        "version": 1,
        "generated": data["generated"],
        "items": {
            r["id"]: {
                "types": ["grant"],
                "disciplines": [],
                "flags": [],
                "excluded": [],
                "materials": [],
                "costs": [],
                "funding": [],
                "modes": [],
                "dates": [],
                "facts": [],
                "required": None,
                "preferences": [],
            }
            for r in rows
        },
    }
    details = tags["items"]
    interval = dict(observed="2026-12-29T13:00:00Z", expires="2026-12-29T15:00:00Z")

    def supplement(field, value):
        return dict(
            field=field, value=value, locator=f"evidence.guides.example.facts.{field}", **interval
        )

    details["known"].update(
        disciplines=["materials", "engineering"],
        flags=["bachelor", "international", "waiver", "summer", "stipend", "funded", "individual"],
        materials=["CV", "Transcript"],
        costs=["Registration fee: EUR 20"],
        funding=["Stipend: USD 500 per month"],
        modes=["hybrid"],
        dates=[
            {"event": "project_start", "value": "2027-06-10"},
            {"event": "project_end", "value": "2027-07-30"},
        ],
        facts=[
            dict(field="discipline", value="materials", locator="title"),
            dict(field="eligibility", value="conditions", locator="evidence.eligibility"),
            dict(field="language_waiver", value="English-medium", locator="evidence.requirements"),
            supplement("applicants", "Individuals"),
            supplement("stipend", "USD 500 per month"),
        ],
        required={
            "op": "all",
            "args": [
                dict(op="in", field="degree", values=["bachelor"], evidence="Undergraduates only"),
                {
                    "op": "waiver",
                    "args": [
                        dict(op="range", field="ielts", min=7, evidence="IELTS 7"),
                        dict(
                            op="in",
                            field="english_medium",
                            values=["yes"],
                            evidence="English-medium education accepted instead",
                        ),
                    ],
                },
            ],
        },
    )
    rows[1]["title"] = "Materials research internship for international students"
    rows[1]["evidence"]["fields"]["title"] = rows[1]["title"]
    rows[1]["rules"] = {}
    details["restricted"].update(
        excluded=["individual"],
        facts=[supplement("institution", "Universities only")],
        required=dict(
            op="in",
            field="applicant",
            values=["university"],
            evidence="Universities only",
            **interval,
        ),
    )
    details["long-title"].update(
        flags=["stipend", "funded"],
        funding=["Grant: EUR 10", "Stipend: GBP 30"],
        facts=[
            dict(field="grant", value="EUR 10", locator="evidence.requirements.grant"),
            supplement("stipend", "GBP 30"),
        ],
    )
    for uid in ("conflict", "expired"):
        details[uid]["required"] = dict(
            op="in", field="degree", values=["bachelor"], evidence="Undergraduates only"
        )
    rows[0]["evidence"]["eligibility"] = '<img src="https://example.org/leak"> test'
    rows[0]["url"] = "javascript:void(0)"
    return data, tags


def capture(page, out, key, report):
    page.mouse.move(1, 1)
    page.wait_for_timeout(160)
    legibility.assert_fit(page)
    raw = page.screenshot(path=out / f"{key}.png", animations="disabled")
    report["screens"][key] = hashlib.sha256(raw).hexdigest()
    result = page.evaluate("""async () => {
      const r = await axe.run({runOnly:{type:'tag',values:[
        'wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}});
      return {version:axe.version, passes:r.passes.map(v=>v.id),
        violations:r.violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),
        incomplete:r.incomplete.map(v=>v.id)};
    }""")
    report["axe"][key] = result
    assert not result["violations"], (key, result["violations"])


def filters_fit(page):
    legibility.assert_fit(page)
    issues = page.evaluate("""()=>Array.from(document.querySelectorAll(
      '#filters, #filters label, .criteria, .options, #applied'
    )).filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+1).map(e=>e.id||e.textContent)""")
    assert not issues, (page.viewport_size, issues)


def fill_profile(page, answers):
    page.click("#pref")
    for field, value in answers.items():
        el = page.locator("#profile-" + field)
        el.evaluate("el=>{const more=el.closest('details'); if(more) more.open=true;}")
        if el.evaluate("el=>el.tagName") == "SELECT":
            el.select_option(value)
        else:
            el.fill(str(value))
    page.click("#body .primary")
    expect(page.locator("dialog")).not_to_be_visible()


def download(page):
    page.click("#manage")
    with page.expect_download() as event:
        page.get_by_role("button", name="JSON", exact=True).click()
    raw = event.value.path().read_bytes()
    assert REGION.encode() not in raw
    page.click("#close")
    return json.loads(raw)["items"]


def exercises(browser, base, name, out, report):
    page = browser.new_page(
        locale="en", viewport=dict(width=1280, height=820), reduced_motion="reduce", has_touch=True
    )
    page.set_default_timeout(7000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.clock.set_fixed_time(legibility.CLOCK)
    data, tags = fixtures()
    page.route("**/api/v1/index.json", lambda r: r.fulfill(json=data))
    page.route("**/api/v1/semantics.json", lambda r: r.fulfill(json=tags))
    if name == "chromium":
        page.add_init_script(
            files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf8")
        )
    page.goto(base)
    page.wait_for_selector(".entry")
    page.evaluate(
        """privateAnswer=>{
      localStorage.setItem('opin.nexus.profile',JSON.stringify({
        degree:'bachelor',discipline:privateAnswer,age:22
      }));
      localStorage.setItem('opin.nexus.searches',JSON.stringify([
        {q:'Materials',layer:'active',kind:'grant'}
      ]));
      localStorage.setItem('opin.nexus.saved','["known"]');
    }""",
        REGION,
    )
    page.reload()
    page.wait_for_selector(".entry")
    expect(page.locator("#availability")).not_to_be_visible()
    expect(page.locator("[data-id=known] .mark")).to_have_attribute("aria-pressed", "true")
    page.click("#manage")
    page.click(".savedSearch button")
    expect(page.locator("#q")).to_have_value("Materials")
    page.click("#reset")
    page.click("[data-id=unknown] h3 button")
    assert not page.locator("dialog img, dialog a.primary[href]").count()
    expect(page.locator(".eligibility")).to_contain_text("example.org/leak")
    page.click("#close")
    fill_profile(
        page,
        dict(
            applicant="individual",
            english_medium="yes",
            ielts=5.5,
            enrollment="final_year",
            study_country="CN",
            project_start="2027-05-01",
        ),
    )
    page.click("#pref")
    with page.expect_download() as file:
        page.get_by_role("button", name="Export saved profile").click()
    saved = json.loads(file.value.path().read_bytes())
    assert saved["age"] == 22 and saved["discipline"] == REGION and saved["ielts"] == 5.5
    page.click("#close")
    page.click("#toggle")
    page.click("#conditions summary")
    page.select_option("#discipline", "materials")
    page.check("#individual")
    page.check("#waiver")
    page.select_option("#sort", "eligibility")
    assert (
        page.locator("[data-id=unknown]").count()
        and not page.locator("[data-id=restricted]").count()
    )
    page.uncheck("#keep")
    expect(page.locator(".entry")).to_have_count(1)
    page.select_option("#fit", "met")
    page.eval_on_selector(
        "#after", "el=>{el.value='2027-01-03';el.dispatchEvent(new Event('change'))}"
    )
    page.eval_on_selector(
        "#before", "el=>{el.value='2027-01-03';el.dispatchEvent(new Event('change'))}"
    )
    expect(page.locator(".entry")).to_have_attribute("data-id", "known")
    if name == "chromium":
        capture(page, out, "filters-en", report)
    for width, height in [(320, 568), (390, 844), (844, 390)]:
        page.set_viewport_size(dict(width=width, height=height))
        filters_fit(page)
        if width == 320 and name == "chromium":
            page.eval_on_selector("#conditions", "el=>el.scrollIntoView()")
            capture(page, out, "filters-320", report)
    page.set_viewport_size(dict(width=1280, height=820))
    page.click("#remember")
    page.click("#close")
    page.click("#reset")
    page.click("#manage")
    page.click(".savedSearch button")
    assert page.input_value("#after") == "2027-01-03" and not page.is_checked("#keep")
    assert [r["id"] for r in download(page)] == ["known"]
    page.click("#reset")
    expect(page.locator("#individual")).to_be_visible()
    for sort in ["funding", "eligibility", "relevance", "completeness", "updated", "deadline"]:
        page.select_option("#sort", sort)
    page.select_option("#sort", "funding")
    for stamp in ["2026-12-29T12:59:59Z", "2026-12-29T15:00:00Z"]:
        page.clock.set_fixed_time(stamp)
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator("[data-id=known] .why")).to_have_text("Funding to check")
        expect(page.locator("[data-id=long-title] .why")).to_have_text("Funding listed")
        page.click("[data-id=known] h3 button")
        expect(page.locator(".money")).not_to_contain_text("USD 500")
        expect(page.locator(".annotations")).to_contain_text("USD 500")
        page.click("#close")
        page.check("#individual")
        expect(page.locator("[data-id=restricted]")).to_be_visible()
        page.uncheck("#keep")
        expect(page.locator(".entry")).to_have_count(0)
        page.uncheck("#individual")
        page.select_option("#support", "stipend")
        expect(page.locator(".entry")).to_have_count(0)
        page.select_option("#support", "funded")
        expect(page.locator(".entry")).to_have_attribute("data-id", "long-title")
        page.select_option("#support", "")
        page.check("#keep")
    page.clock.set_fixed_time(legibility.CLOCK)
    page.select_option("#sort", "deadline")
    for uid, verdict in [
        ("conflict", "Conflicting requirements"),
        ("restricted", "Ineligible"),
        ("expired", "Insufficient information"),
        ("known", "Known requirements met"),
    ]:
        page.click(f"[data-id={uid}] h3 button")
        expect(page.locator(".verdict")).to_have_text(verdict)
        if uid == "known":
            expect(page.locator(".money")).to_contain_text("EUR 20")
            expect(page.locator(".money")).to_contain_text("USD 500")
            expect(page.locator(".materials")).to_contain_text("Transcript")
            expect(page.locator(".checks")).to_contain_text("English-medium")
            page.eval_on_selector(".eligibility", "el=>el.scrollIntoView()")
            if name == "chromium":
                capture(page, out, "waiver", report)
            page.clock.set_fixed_time("2027-01-05T14:00:00Z")
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(page.locator(".verdict")).to_have_text("Insufficient information")
            expect(page.locator("#panelTitle .archive")).to_have_count(1)
            page.clock.set_fixed_time(legibility.CLOCK)
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(page.locator(".verdict")).to_have_text("Known requirements met")
        page.click("#close")
        expect(page.locator("dialog")).not_to_be_visible()
    page.set_viewport_size(dict(width=390, height=844))
    for uid in ["known", "conflict", "restricted"]:
        page.tap(f"[data-id={uid}] .pick")
    page.click("#compare")
    expect(page.locator(".chosen .cell")).to_have_count(3)
    expect(page.locator(".matrix")).to_contain_text("EUR 20")
    expect(page.locator(".matrix")).to_contain_text("USD 500")
    for width, height in [(320, 568), (844, 390), (1280, 820), (2560, 1080)]:
        page.set_viewport_size(dict(width=width, height=height))
        legibility.assert_fit(page)
        if name == "chromium" and width in {320, 1280}:
            capture(page, out, f"comparison-{width}", report)
    page.keyboard.press("Escape")
    expect(page.locator("#compare")).to_be_focused()
    page.click("#lang")
    page.wait_for_selector(".entry")
    page.click("#compare")
    expect(page.locator(".chosen .cell")).to_have_count(3)
    page.locator(".chosen .cell button").nth(1).click()
    expect(page.locator(".chosen .cell")).to_have_count(2)
    page.click("#close")
    page.click("#pref")
    page.set_viewport_size(dict(width=1280, height=1080))
    page.locator(".moreProfile summary").first.click()
    if name == "chromium":
        capture(page, out, "profile-zh", report)
        page.emulate_media(forced_colors="active")
        capture(page, out, "profile-contrast", report)
    page.once("dialog", lambda prompt: prompt.accept())
    page.get_by_role("button", name="删除本地资料").click()
    assert page.evaluate("localStorage.getItem('opin.nexus.profile')") is None
    tags["generated"] = "2021-01-01T00:00:00Z"
    page.reload()
    page.wait_for_selector("#availability")
    expect(page.locator("#fit")).to_be_disabled()
    page.click("[data-id=known] h3 button")
    expect(page.locator(".verdict")).to_have_text("信息不足")
    page.unroute("**/api/v1/semantics.json")
    page.route("**/api/v1/semantics.json", lambda r: r.abort())
    page.reload()
    page.wait_for_selector("#availability")
    expect(page.locator(".verdict")).to_have_text("信息不足")
    page.click("#close")
    page.fill("#q", "Materials")
    expect(page.locator("[data-id=known]")).to_be_visible()
    assert not errors, errors
    assert all(url.startswith(base) and REGION not in url for url in requests)
    page.close()
    report["engines"][name] = browser.version
    print(name, "PASS", flush=True)


def evidence_controls(browser, base, name, out, report):
    """Exercise independent expiry, official links and profile scales with loopback data."""
    data, tags = fixtures()
    student = next(r for r in data["items"] if r["id"] == "known")
    terms = tags["items"]["known"]
    proof = dict(observed="2026-12-29T13:00:00Z", expires="2026-12-29T15:00:00Z")
    apply = "https://example.org/portal"
    student["deadline"] = ""
    student["evidence"]["detail"] = dict(
        url="https://example.org/terms",
        section="Admission and fees",
        materials=[
            dict(kind="cv", label="CV", status="required"),
            dict(kind="transcript", label="Transcript", status="later"),
        ],
        money=[dict(kind="registration_fee", label="Registration fee: EUR 20")],
        facts=dict(apply_url=apply, rolling="Year round", limit="One project at a time"),
        **proof,
    )
    terms["materials"] = ["CV (required)", "Transcript (later)"]
    for field, value, key in [
        ("registration_fee", "Registration fee: EUR 20", "money.0.label"),
        ("cv", "CV", "materials.0.label"),
        ("transcript", "Transcript", "materials.1.label"),
        ("apply_url", apply, "facts.apply_url"),
        ("rolling", "Year round", "facts.rolling"),
        ("limit", "One project at a time", "facts.limit"),
    ]:
        terms["facts"].append(
            dict(field=field, value=value, locator="evidence.detail." + key, **proof)
        )
    terms["required"] = dict(
        op="all",
        args=[
            dict(
                op="in",
                field="degree",
                values=["bachelor"],
                evidence="Undergraduates only",
                **proof,
            ),
            dict(
                op="not",
                args=[
                    dict(
                        op="all",
                        args=[
                            dict(
                                op="in",
                                field="degree",
                                values=["phd"],
                                evidence="Doctoral students",
                                **proof,
                            ),
                            dict(
                                op="in",
                                field="enrollment",
                                values=["enrolled"],
                                evidence="Enrolled",
                                **proof,
                            ),
                        ],
                    )
                ],
            ),
            dict(
                op="if",
                args=[
                    dict(
                        op="range",
                        field="gpa_scale",
                        min=4,
                        max=4,
                        evidence="Four-point scale",
                        **proof,
                    ),
                    dict(op="range", field="gpa", min=3.5, evidence="Minimum GPA", **proof),
                ],
            ),
            dict(
                op="in",
                field="target_degree",
                values=["phd"],
                evidence="Pursuing a doctorate",
                **proof,
            ),
        ],
    )
    # A gate is not a requirement, a preference does not confer eligibility, and
    # active links still need an explicit source and safe public destination.
    tags["items"]["long-title"].update(
        required=dict(
            op="if",
            args=[
                dict(op="in", field="invited", values=["yes"], evidence="If invited"),
                dict(op="unknown", field="applicant", evidence="Check terms"),
            ],
        ),
        preferences=[dict(op="range", field="age", min=18, evidence="Preference")],
    )
    tags["items"]["long-title"]["facts"].extend(
        dict(field="apply_url", value=url, locator="evidence.detail.facts.apply_url")
        for url in (
            "javascript:void(0)",
            "https://localhost/path",
            "https://user@example.org/",
            "https://127.0.0.1/path",
        )
    )
    page = browser.new_page(locale="en", viewport={"width": 360, "height": 780}, has_touch=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time(legibility.CLOCK)
    if name == "chromium":
        page.add_init_script(
            files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf8")
        )
    page.route("**/api/v1/index.json", lambda route: route.fulfill(json=data))
    page.route("**/api/v1/semantics.json", lambda route: route.fulfill(json=tags))
    page.goto(base)
    page.wait_for_selector(".entry")
    fill_profile(
        page,
        dict(
            degree="bachelor",
            enrollment="enrolled",
            gpa=3.6,
            gpa_scale=4,
            target_degree="phd",
            team_size=2,
            partners=1,
            invited="yes",
            kaust_affiliation="no",
        ),
    )
    page.tap("#toggle")
    page.tap("#actionable")
    assert {r["id"] for r in download(page)} == {"restricted", "known"}
    page.tap("#apply")
    expect(page.locator(".entry")).to_have_attribute("data-id", "known")
    for key in ("cost", "funding_evidence", "materials", "requirements"):
        page.tap("#" + key)
        expect(page.locator(".entry")).to_have_attribute("data-id", "known")
    page.tap("#remember")
    page.click("#close")
    page.reload()
    page.wait_for_selector(".entry")
    expect(page.locator("#actionable")).to_be_checked()
    expect(page.locator("#keep")).to_be_checked()
    expect(page.locator(".entry .date")).to_have_text("Rolling applications")
    page.tap(".entry h3 button")
    expect(page.locator(".dates")).to_contain_text("Rolling applications")
    expect(page.locator("#body")).to_contain_text("One project at a time")
    expect(page.locator(".eligibility")).to_contain_text("Maximum GPA = 4")
    expect(page.locator(".eligibility")).to_contain_text("Target degree · Doctorate")
    expect(page.locator(".actions .apply")).to_have_attribute("href", apply)
    expect(page.locator(".actions .apply")).to_have_attribute("rel", "noreferrer noopener")
    expect(page.locator(".verdict")).to_have_text("Known requirements met")
    expect(page.locator(".materials")).to_contain_text("Later stage")
    expect(page.locator(".checks .mismatch")).to_have_count(0)
    expect(page.locator(".checks")).to_contain_text("required.args.2.args.1.evidence")
    assert page.evaluate("panel.clientWidth>=innerWidth-1 && panel.clientHeight>=innerHeight-1")
    if name == "chromium":
        page.eval_on_selector(".money", "el=>el.scrollIntoView()")
        capture(page, out, "documents-360", report)
    page.clock.set_fixed_time("2026-12-29T15:00:00Z")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator(".actions .apply")).to_have_count(0)
    expect(page.locator(".materials")).to_have_count(0)
    expect(page.locator(".dates")).not_to_contain_text("Rolling applications")
    expect(page.locator("#body > .risk")).not_to_contain_text("One project at a time")
    expect(page.locator(".money")).not_to_contain_text("EUR 20")
    expect(page.locator(".verdict")).to_have_text("Insufficient information")
    page.click("#close")
    expect(page.locator(".entry")).to_have_count(0)
    page.click("#reset")
    page.click("[data-id=long-title] h3 button")
    expect(page.locator(".actions .apply")).to_have_count(0)
    assert not errors, errors
    page.close()
    report.setdefault("empiria", {})[name] = "PASS"


def reference_filter(index, extension, filters, strict, pending=None):
    """Audit browser inclusion against the published tags only, without re-labelling sources."""
    found = set()
    at = datetime.fromisoformat(index["generated"])
    flags = {k if v is True else v for k, v in filters.items() if k not in ("discipline", "type")}

    def verified(tags, facts):
        current = set(tags)
        fields = {f["field"] for f in facts}
        for tag, evidence in {
            "individual": fields.intersection({"applicants", "institution"}) or {"eligibility"},
            "international": {"eligibility"},
            "funded": {
                "grant",
                "scholarship",
                "stipend",
                "funding",
                "applicants",
                "travel",
                "housing_support",
            },
            "waiver": {"language_waiver"},
        }.items():
            if tag in current and not any(
                f["field"] in evidence
                and (not f.get("observed") or datetime.fromisoformat(f["observed"]) <= at)
                and (not f.get("expires") or at < datetime.fromisoformat(f["expires"]))
                for f in facts
            ):
                current.remove(tag)
        return current

    for r in index["items"]:
        if r["layer"] == "archive":
            continue
        s = extension["items"][r["id"]]
        if filters["type"] not in s["types"] and (strict or s["types"] != ["other"]):
            continue
        discipline = filters.get("discipline")
        if (
            discipline
            and discipline not in s["disciplines"]
            and not (discipline == "engineering" and "engineering" in s["flags"])
            and (strict or s["disciplines"])
        ):
            continue
        fresh = (
            r["status"] != "unavailable"
            and not r["conflicts"]
            and r["observed"]
            and r["expires"]
            and datetime.fromisoformat(r["observed"]) <= at < datetime.fromisoformat(r["expires"])
        )
        missing_flags = flags - verified(s["flags"], s["facts"]) if fresh else flags
        if strict and (not fresh or missing_flags):
            continue
        if fresh and flags.intersection(verified(s["excluded"], s["facts"])):
            continue
        found.add(r["id"])
        if pending is not None:
            missing = set(missing_flags)
            if filters["type"] not in s["types"]:
                missing.add("type:" + filters["type"])
            if (
                discipline
                and not s["disciplines"]
                and not (discipline == "engineering" and "engineering" in s["flags"])
            ):
                missing.add("discipline:" + discipline)
            if not fresh:
                missing.add("source_needs_review")
            if missing:
                pending[r["id"]] = sorted(missing)
    return found


def scenarios(browser, base, site, report):
    raw = (site / "api/v1/index.json").read_bytes()
    index = json.loads(raw)
    extension = json.loads((site / "api/v1/semantics.json").read_bytes())
    assert index["generated"] == extension["generated"]
    report["snapshot"] = dict(generated=index["generated"], sha256=hashlib.sha256(raw).hexdigest())
    # Keep the v0.10.0 profile fixed even when the refreshed corpus crosses New Year.
    paths = {
        "A": (
            dict(
                degree="bachelor",
                enrollment="enrolled",
                discipline="marine",
                study_country="CN",
                residence="CN",
                funding="funded",
                project_start="2027-06-01",
                project_end="2027-09-01",
            ),
            dict(type="research_internship", discipline="marine", support="funded", summer=True),
            "Confirm project dates, eligibility, location outside mainland China and funding.",
        ),
        "B": (
            dict(
                degree="bachelor",
                enrollment="enrolled",
                discipline="materials",
                applicant="individual",
            ),
            dict(
                type="competition",
                discipline="engineering",
                individual=True,
                students="international",
            ),
            "Confirm materials scope, international participation and direct entry.",
        ),
        "C": (
            dict(
                applicant="individual", nomination="no", open_license="yes", maintenance_only="yes"
            ),
            dict(type="grant", open_source=True, individual=True),
            "Confirm maintenance scope, individual submission and no nomination.",
        ),
        "D": (
            dict(
                applicant="individual",
                enrollment="enrolled",
                nationality="IN",
                study_country="FR",
                english_medium="yes",
            ),
            dict(type="scholarship", students="international", waiver=True),
            "Confirm eligibility and proof required to waive the language test.",
        ),
        "E": ({}, dict(fit="pending"), "Review unconfirmed terms with the provider."),
    }
    report["scenarios"] = {}
    for case, (profile, filters, question) in paths.items():
        page = browser.new_page(locale="en")
        page.clock.set_fixed_time(index["generated"])
        page.goto(base)
        page.wait_for_selector(".entry")
        if profile:
            fill_profile(page, profile)
        page.click("#toggle")
        page.click("#conditions summary")
        for k, v in filters.items():
            if v is True:
                page.check("#" + k)
            else:
                page.select_option("#" + k, v)
        page.select_option("#sort", "eligibility")
        discovery = download(page)
        sample = []
        for i, r in enumerate(discovery[:3]):
            sample.append(
                dict(
                    id=r["id"],
                    source=r["source"],
                    url=r["url"],
                    explanation=page.locator(".why").nth(i).inner_text(),
                )
            )
        page.uncheck("#keep")
        strict = download(page)
        assert {r["id"] for r in strict} <= {r["id"] for r in discovery}
        audit = {}
        if case != "E":
            pending = {}
            for label, items in [("retained", discovery), ("strict", strict)]:
                expected = reference_filter(
                    index,
                    extension,
                    filters,
                    label == "strict",
                    pending if label == "retained" else None,
                )
                observed = {r["id"] for r in items}
                audit[label] = dict(
                    expected=len(expected),
                    set_sha256=hashlib.sha256("\n".join(sorted(observed)).encode()).hexdigest(),
                    false_inclusions=sorted(observed - expected),
                    false_exclusions=sorted(expected - observed),
                )
                assert len(observed) == len(items)
                assert observed == expected, (case, label, audit)
            assert set(pending) == {r["id"] for r in discovery} - {r["id"] for r in strict}
            audit["missing_among_retained_only_nonexclusive"] = Counter(
                key for values in pending.values() for key in values
            )
            audit["active_universe"] = sum(r["layer"] != "archive" for r in index["items"])
            audit["verified_among_retained"] = sum(r["layer"] == "verified" for r in discovery)
            audit["verified_among_strict"] = sum(r["layer"] == "verified" for r in strict)
        else:
            unruled = {
                r["id"]
                for r in index["items"]
                if r["layer"] != "archive" and not extension["items"][r["id"]]["required"]
            }
            assert unruled <= {r["id"] for r in discovery}
            audit["without_requirements_retained"] = len(unruled)
        uid, url, locator, finding = SPOT_CHECKS[case]
        spot = dict(
            id=uid,
            reviewed_on="2026-12-29",
            review_method="agent_read_official_source",
            url=url,
            locator=locator,
            finding=finding,
            in_snapshot=uid in extension["items"],
            in_exploratory_results=any(r["id"] == uid for r in discovery),
            matches_published_filters=any(r["id"] == uid for r in strict) if case != "E" else None,
        )
        eligibility = {}
        if case != "E":
            page.select_option("#fit", "review")
            potential = download(page)
            page.select_option("#fit", "met")
            met = download(page)
            assert (
                {r["id"] for r in met} <= {r["id"] for r in potential} <= {r["id"] for r in strict}
            )
            eligibility = dict(
                after_excluding_ineligible=len(potential),
                known_requirements_met=len(met),
                verified_and_known_requirements_met=sum(r["layer"] == "verified" for r in met),
                still_uncertain=len(potential) - len(met),
                explicitly_ineligible=len(strict) - len(potential),
            )
        if spot["in_snapshot"]:
            page.goto(base + "#opportunity=" + uid)
            page.wait_for_selector(".verdict")
            spot["local_decision"] = page.locator(".verdict").inner_text()
            spot["applicant_profile_supplied"] = bool(profile)
            spot["additional_terms"] = page.eval_on_selector_all(
                ".eligibility a[href]", "links=>links.map(a=>a.href)"
            )
            if case == "E":
                assert spot["in_exploratory_results"]
                assert spot["local_decision"] == "Insufficient information"
        report["scenarios"][case] = dict(
            synthetic_profile=profile,
            filters=filters,
            retained=len(discovery),
            confirmed_filter_values=len(strict) if case != "E" else None,
            decisions_with_confirmed_filters=eligibility,
            strict_sample=[r["id"] for r in strict[:10]] if case != "E" else [],
            sample=sample,
            browser_against_published_tags=audit,
            official_spot_check=spot,
            check=question,
            full_official_false_inclusions="NOT_RUN",
            full_official_false_exclusions="NOT_RUN",
        )
        page.close()


def zoom(engine, base, report):
    """Exercise actual tab zoom with a temporary, isolated local test extension."""
    with TemporaryDirectory() as work:
        extension = Path(work) / "extension"
        extension.mkdir()
        (extension / "manifest.json").write_text(
            json.dumps(
                dict(
                    manifest_version=3,
                    name="Local OPin tab zoom",
                    version="1.0",
                    background=dict(service_worker="zoom.js"),
                )
            ),
            encoding="utf8",
        )
        (extension / "zoom.js").write_text(
            "chrome.runtime.onInstalled.addListener(()=>{})", encoding="utf8"
        )
        with engine.launch_persistent_context(
            str(Path(work) / "profile"),
            channel="chromium",
            headless=True,
            viewport=dict(width=1280, height=900),
            args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
        ) as context:
            worker = (
                context.service_workers[0]
                if context.service_workers
                else context.wait_for_event("serviceworker", timeout=10000)
            )
            page = context.pages[0]
            page.goto(base)
            page.wait_for_selector(".entry")
            page.locator(".pick").nth(0).click()
            page.locator(".pick").nth(1).click()
            for factor in (1, 1.25, 1.5, 2, 3, 4):
                level = worker.evaluate(
                    """async z=>{
                  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
                  await chrome.tabs.setZoom(tab.id,z);
                  return await chrome.tabs.getZoom(tab.id)
                }""",
                    factor,
                )
                assert abs(level - factor) < 0.001
                page.wait_for_timeout(220)
                legibility.assert_fit(page)
                for control in ["compare", "pref"]:
                    page.click("#" + control)
                    legibility.assert_fit(page)
                    page.click("#close")
                report["zoom"].append([level, page.evaluate("[innerWidth,innerHeight]")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--site", type=Path, default=Path("docs"))
    parser.add_argument(
        "--webkit-path", type=Path, help="WebKit launcher with local runtime libraries"
    )
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--chrome", action="store_true")
    parser.add_argument("--zoom", action="store_true")
    parser.add_argument(
        "--engines",
        nargs="+",
        default=["chromium", "firefox", "webkit"],
        choices=["chromium", "firefox", "webkit"],
    )
    args = parser.parse_args()
    out = args.output
    if out.resolve().is_relative_to(args.site.resolve()):
        parser.error("Save evidence outside the public site")
    out.mkdir(parents=True, exist_ok=False)
    report = dict(
        status="FAIL",
        at=datetime.now(UTC).isoformat(),
        engines={},
        zoom=[],
        screens={},
        axe={},
        layouts=[],
        assets={
            str(path): hashlib.sha256((args.site / path).read_bytes()).hexdigest()
            for path in (
                "index.html",
                "assets/cognition.js",
                "assets/nexus.js",
                "assets/nexus.css",
                "api/v1/semantics.json",
            )
        },
    )
    try:
        with (
            ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=args.site)) as server,
            sync_playwright() as p,
        ):
            Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/"
            for name in args.engines + (["chrome"] if args.chrome else []):
                engine = p.chromium if name == "chrome" else getattr(p, name)
                opts = {"channel": "chrome"} if name == "chrome" else {}
                if name == "webkit" and args.webkit_path:
                    opts = {"executable_path": str(args.webkit_path.resolve())}
                with engine.launch(**opts) as browser:
                    exercises(browser, base, name, out, report)
                    evidence_controls(browser, base, name, out, report)
                    if name == "chromium":
                        scenarios(browser, base, args.site, report)
                        pending = [
                            r["id"]
                            for r in json.loads((args.site / "api/v1/index.json").read_bytes())[
                                "items"
                            ]
                            if r["evidence"].get("fields", {}).get("prize", {}).get("state")
                            == "needs_review"
                        ]
                        page = browser.new_page(locale="en")
                        for uid in pending:
                            page.goto(base + "#opportunity=" + uid)
                            expect(page.locator(".money")).to_contain_text(
                                "Check prize amounts and distribution"
                            )
                        page.close()
                        report["unverified_prizes"] = len(pending)
                        if args.legacy:
                            old = out / "legibility"
                            old.mkdir()
                            log = {"screens": {}, "axe": {}}
                            legibility.visuals(browser, base, old, log)
                            (old / "report.json").write_text(json.dumps(log), encoding="utf8")
                            assert not any(v["violations"] for v in log["axe"].values())
                    if args.legacy:
                        for width, lang in [(360, "zh-CN"), (1280, "en")]:
                            page = browser.new_page(
                                viewport=dict(width=width, height=840), locale=lang
                            )
                            check(page, base, out, name + "-" + lang)
                            page.close()
                            page = browser.new_page(locale=lang)
                            page.clock.set_fixed_time(
                                json.loads((args.site / "api/v1/index.json").read_bytes())[
                                    "generated"
                                ]
                            )
                            errors = []
                            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                            legibility.responsive(page, base, name + "-" + lang, report["layouts"])
                            assert not errors, errors
                            page.close()
            if args.zoom:
                zoom(p.chromium, base, report)
            server.shutdown()
        report["status"] = "PASS"
    finally:
        (out / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    main()
