"""Gate the committed portal the way a reader would meet it.

Runs in CI against docs/ as published: no database, no network, no fixtures. It
checks the claims the site makes about itself — that the feeds parse, that the
numbers on the front page match the dataset, and that nothing unescaped from a
source page survived into the markup.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "docs"
FEED_NS = "https://opendata.org/schemas/opindex/1"


def fail(problems: list[str], message: str) -> None:
    problems.append(message)


def check_dataset(problems: list[str]) -> dict:
    from crawler.models.opportunity import Opportunity
    from crawler.publish import portal_record

    path = SITE / "data" / "opportunities.json"
    if not path.exists():
        fail(problems, "missing docs/data/opportunities.json")
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    items = payload.get("items", [])
    if not items:
        fail(problems, "the published dataset is empty")
    if not payload.get("license") or not payload.get("attribution"):
        fail(problems, "the dataset carries no licence or attribution line")
    for item in items:
        if not str(item["source"]["canonical_url"]).startswith("https://"):
            fail(problems, f"{item['id']}: canonical url is not https")
        record = Opportunity.model_validate(item)
        if record != portal_record(record):
            fail(problems, f"{record.id}: unfiltered publisher prose in the public dataset")
        grade = item["verification"]["source_grade"]
        if grade not in {"A", "B", "C"}:
            fail(problems, f"{item['id']}: grade {grade} was published")
    counts = payload.get("counts", {})
    if counts.get("publishable") != len(items):
        fail(problems, f"dataset count {counts.get('publishable')} != {len(items)} items")
    return payload


def check_rss(problems: list[str], expected: int) -> None:
    path = SITE / "feed.xml"
    if not path.exists():
        fail(problems, "missing docs/feed.xml")
        return
    root = ET.fromstring(path.read_text(encoding="utf-8"))  # noqa: S314 - our own file
    items = root.findall("channel/item")
    if len(items) > expected:
        fail(problems, f"rss has {len(items)} items for {expected} records")
    for item in items:
        link = item.findtext("link") or ""
        if not link.startswith("https://"):
            fail(problems, f"rss item links to unsafe url: {link}")
        if item.find("description") is not None and "<" in (item.findtext("description") or ""):
            fail(problems, "rss description contains markup")


def check_ics(problems: list[str]) -> None:
    path = SITE / "calendar.ics"
    if not path.exists():
        fail(problems, "missing docs/calendar.ics")
        return
    text = path.read_bytes().decode("utf-8")
    if not text.startswith("BEGIN:VCALENDAR") or "END:VCALENDAR" not in text:
        fail(problems, "calendar.ics is not a VCALENDAR")
    if "\r\n" not in text:
        fail(problems, "calendar.ics does not use CRLF line endings")
    uids = re.findall(r"^UID:(.+)$", text, re.M)
    if len(uids) != len(set(uids)):
        fail(problems, "calendar.ics repeats an event UID")


def check_subscriptions(problems: list[str], payload: dict) -> None:
    """Check the same snapshot reaches every RSS and category ICS subscription."""
    from crawler.models.opportunity import Opportunity
    from crawler.publish import build_ics, build_rss
    from crawler.security.urls import validate_public_url

    feed = SITE / "feed.xml"
    if not feed.is_file():
        fail(problems, "missing root subscription")
        return
    root = ET.fromstring(feed.read_bytes())  # noqa: S314 - the local export
    site_url = validate_public_url(root.findtext("channel/link") or "")
    stamp = payload["generated_at"]
    records = [Opportunity.model_validate(o) for o in payload["items"]]
    groups = {SITE: records}
    for record in records:
        for category in record.categories:
            groups.setdefault(SITE / "category" / category, []).append(record)
    for folder, items in groups.items():
        rss = folder / "feed.xml"
        expected = build_rss(items, site_url=site_url, generated_at=stamp)
        if not rss.is_file() or rss.read_text(encoding="utf-8") != expected:
            fail(problems, f"{rss.relative_to(SITE)} does not match dataset")
        if folder != SITE:
            calendar = folder / "calendar.ics"
            events = build_ics(items, generated_at=stamp).encode()
            if not calendar.is_file() or calendar.read_bytes() != events:
                fail(problems, f"{calendar.relative_to(SITE)} does not match dataset")


def check_pages(problems: list[str]) -> None:
    pages = sorted(SITE.rglob("*.html"))
    if not pages:
        fail(problems, "no html pages under docs/")
    for page in pages:
        markup = page.read_text(encoding="utf-8")
        depth = len(page.relative_to(SITE).parts) - 1
        prefix = "../" * max(depth, 0)
        for src in re.findall(r'<script[^>]*src="([^"]+)"', markup):
            if not src.startswith(prefix + "assets/"):
                fail(problems, f"{page.relative_to(SITE)}: script loaded from {src}")
        for href in re.findall(r'<link[^>]*href="([^"]+)"', markup):
            if href.startswith(("http://", "//")):
                fail(problems, f"{page.relative_to(SITE)}: insecure asset link {href}")
        if 'http-equiv="Content-Security-Policy"' not in markup:
            fail(problems, f"{page.relative_to(SITE)}: no CSP meta")
        if re.search(r'<img[^>]+src="https?://', markup):
            fail(problems, f"{page.relative_to(SITE)}: hosts a third-party image")
    if not (SITE / ".nojekyll").exists():
        fail(problems, "docs/.nojekyll is missing; Pages would ignore underscore folders")


def check_status(problems: list[str], payload: dict) -> None:
    path = SITE / "data" / "status.json"
    if not path.exists():
        fail(problems, "missing docs/data/status.json")
        return
    status = json.loads(path.read_text(encoding="utf-8"))
    limits = status.get("known_limits") or []
    if not limits:
        fail(problems, "status.json declares no known limits")
    counts = status.get("counts", {})
    if counts.get("quarantined", 0) <= 0:
        fail(problems, "status.json claims a run where nothing was ever held back")
    if counts.get("publishable") != len(payload.get("items", [])):
        fail(problems, "status.json and the dataset disagree on the record count")
    if counts != payload.get("counts"):
        fail(problems, "status and dataset counts disagree")


def check_availability(problems: list[str], payload: dict) -> None:
    from crawler.availability import availability, instant
    from crawler.models.opportunity import DATE_FIELDS, Opportunity
    from crawler.site import _card, detail_page

    now = instant(payload["generated_at"])
    total = 0
    home = "classic.html" if (SITE / "api/v1/index.json").exists() else "index.html"
    groups = {home: [], "open.html": []}
    for row in payload["items"]:
        # Restore private padding only to render month/year text as the builder
        # did. The actual availability check still uses the public record.
        fields = dict(row)
        for key, value in payload.get("coarse_dates", {}).get(row["id"], {}).items():
            if key not in DATE_FIELDS:
                fail(problems, f"{row['id']}: unexpected coarse date")
                continue
            fields[key] = value + ("-01-01" if len(value) == 4 else "-01")
        item = Opportunity.model_validate(fields)
        info = availability(item, now)
        if info != payload["quality"][item.id].get("availability") or info != availability(
            Opportunity.model_validate(row), now
        ):
            fail(problems, f"{item.id}: availability does not match evidence")
        total += info["verified_open"]
        page = SITE / "opportunity" / item.id / "index.html"
        if not page.is_file() or page.read_text(encoding="utf8") != detail_page(item, now=now).html:
            fail(problems, f"{item.id}: detail does not match availability")
        active = item.status in {"open", "rolling", "upcoming"}
        groups[home].append(_card(item, now=now, hidden=not active))
        if active:
            groups["open.html"].append(_card(item, now=now))
        nested = _card(item, now=now, depth=2)
        groups.setdefault(f"source/{item.source.source_id}/index.html", []).append(nested)
        for category in item.categories:
            groups.setdefault(f"category/{category}/index.html", []).append(nested)
    for path, cards in groups.items():
        target = SITE / path
        markup = target.read_text(encoding="utf8") if target.is_file() else ""
        rendered = markup.partition('<div id="results">\n')[2].partition('\n</div><p id="empty"')[0]
        if rendered != "\n".join(cards) or markup.count('<article class="card"') != len(cards):
            fail(problems, f"{path}: listing cards do not match the dataset")
    if total != payload["counts"].get("verified_open"):
        fail(problems, "unsupported verified opening count")


def check_deadlines(problems: list[str], payload: dict) -> None:
    """Every exact cutoff has one event. Coarse dates have none."""
    from datetime import UTC, datetime

    from crawler.models.opportunity import Opportunity
    from crawler.publish import build_ics

    events = (SITE / "calendar.ics").read_bytes().decode().replace("\r\n ", "")
    expected = 0
    for row in payload["items"]:
        record = Opportunity.model_validate(row)
        if (
            record.status in {"open", "rolling", "upcoming"}
            and record.verification.reviewed_at is None
        ):
            fail(problems, f"{record.id}: {record.status} without live verification")
        for field in ("registration_deadline", "submission_deadline"):
            precision = record.date_precision.get(field)
            value = getattr(record, field)
            if precision in {"month", "year"}:
                if value or not payload["coarse_dates"].get(record.id, {}).get(field):
                    fail(problems, f"{record.id}: invalid coarse date")
            elif value:
                expected += 1
                stamp = (
                    value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
                    if isinstance(value, datetime)
                    else value.strftime("%Y%m%d")
                )
                if stamp not in events:
                    fail(problems, f"{record.id}: calendar time missing")
        single = SITE / "opportunity" / record.id / "calendar.ics"
        if (
            single.read_bytes()
            != build_ics([record], generated_at=payload["generated_at"]).encode()
        ):
            fail(problems, f"{record.id}: stale single-event calendar")
    expected += events.count("SUMMARY:Withdrawn deadline")
    if (SITE / "calendar.ics").read_bytes().decode().replace("\r\n", "\n") != build_ics(
        [Opportunity.model_validate(o) for o in payload["items"]],
        generated_at=payload["generated_at"],
    ).replace("\r\n", "\n"):
        fail(problems, "calendar does not match dataset")
    if expected != events.count("BEGIN:VEVENT"):
        fail(problems, "dataset and calendar disagree on exact cutoff count")


def main() -> int:
    problems: list[str] = []
    if not SITE.exists():
        print(f"error: {SITE} does not exist", file=sys.stderr)
        return 2
    payload = check_dataset(problems)
    if problems and not payload:
        for problem in problems:
            print(f"! {problem}")
        return 1
    expected = len(payload.get("items", []))
    check_rss(problems, expected)
    check_ics(problems)
    check_subscriptions(problems, payload)
    check_pages(problems)
    check_deadlines(problems, payload)
    check_status(problems, payload)
    check_availability(problems, payload)
    if (SITE / "api/v1").exists() or (SITE / "classic.html").exists():
        from tools.nexus import verify

        verify(SITE)
    from crawler.contract import dataset_schema, quality_report

    for name, expected_file in (
        ("dataset-v1-schema.json", dataset_schema()),
        ("quality.json", quality_report(payload)),
    ):
        path = SITE / "data" / name
        if not path.is_file() or json.loads(path.read_bytes()) != expected_file:
            fail(problems, f"Missing or stale {name}")
    for problem in problems:
        print(f"! {problem}")
    if problems:
        print(f"site check: {len(problems)} problem(s)")
        return 1
    print(
        f"site check: PASS — {expected} records, "
        f"{len(list(SITE.rglob('*.html')))} pages, feeds parse"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
