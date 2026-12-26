"""First-party application pages. Do not follow any links from a timetable."""

import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from crawler.adapters.base import Entry, Parsed, make_soup


def facts(key, text, url):
    soup = make_soup(text)
    for node in soup.select("script,style,noscript,nav,footer"):
        node.decompose()
    main = soup.find("main") or soup

    def clean(node):
        return " ".join(node.get_text(" ", strip=True).split())

    body = clean(main)
    result = {"title": clean(main.find("h1") or soup.title or main)[:160]}
    if re.search(
        r"\bapplications (?:are |have (?:been )?)?(?:now )?(?:closed|suspended)\b"
        r"|\bno longer accepting applications\b|\bprogramme (?:is )?cancelled\b",
        body,
        re.I,
    ):
        raise ValueError("Programme status requires review")
    if key in {"amgen", "cern"}:
        markers = re.findall(
            r"applications? (?:will )?(?:open(?:s)?|begin(?:s)?|start(?:s)?)\b(?! now)", body, re.I
        )
        if markers:
            matches = re.findall(
                r"applications? (?:will )?(?:open(?:s)?|begin(?:s)?|start(?:s)?)\b"
                r"(?: on)?\s+(\d{1,2} [A-Za-z]+ 20\d\d)(?! at|, \d)",
                body,
                re.I,
            )
            if len(matches) != 1 or len(markers) != 1:
                raise ValueError("Ambiguous opening date")
            result["opening"] = matches[0]
    if key == "cern":
        from crawler.adapters.cern import section

        result["dates"] = re.findall(r"Before.{0,58}", body, re.I)
        if "eligibility criteria" in body.lower():
            result["section"] = section(main)
        result["criteria"] = [
            line
            for t in main.select("li,p")
            if re.match(r"You (?:are|have|remain|must) ", line := clean(t))
            and re.search(r"student|national of|semesters|enrolled|degree|studies", line, re.I)
        ]
    elif key == "amgen":
        result["dates"] = re.findall(r"APPLICATION DEADLINE:\s*\d{1,2} \w+ 20\d\d", body, re.I)
    elif key == "gsoc":
        result["timeline"] = re.findall(
            r".{0,32}(?:20\d\d Timeline|GSoC contributor application (?:period begins|deadline))",
            body,
            re.I,
        )
    else:
        rows = main.select("tr")
        result["table"] = [[clean(td) for td in tr.select("th,td")] for tr in rows]
        if key == "esa":
            # A global list of "Open" links can shift a link onto the wrong
            # course when the layout of just one row changes.
            result["links"] = []
            for tr, row in zip(rows[1:], result["table"][1:], strict=True):
                if not row or row[-1] != "Open":
                    continue
                cells = tr.find_all(["th", "td"], recursive=False)
                if len(cells) != 5 or len(row) != len(cells):
                    raise ValueError("Unexpected ESA timetable columns")
                (anchor,) = cells[-1].select("a[href]")
                result["links"].append([urljoin(url, anchor["href"]), clean(anchor)])
    return result


def entries_from(key, url, data):
    title = data["title"]

    def make(
        title, raw, end, category="research_academic", *, link=url, start=None, eligibility=""
    ):
        values = {
            "registration_deadline": end.isoformat(),
            "quote": raw,
            "category": category,
            "criteria": eligibility,
        }
        if data.get("opening"):
            start = datetime.strptime(data["opening"], "%d %B %Y").date()
        if start:
            if isinstance(start, datetime):
                if start >= end:
                    raise ValueError("Application period ends before it opens")
            elif start > (end.date() if isinstance(end, datetime) else end):
                raise ValueError("Application period ends before it opens")
            values["opens"] = start.isoformat()
            values["start_quote"] = data.get("opening") or (begin if key == "gsoc" else opens[-1])
        return Entry(link, title, fields=values, listing_url=url)

    if key == "cern":
        (raw,) = [
            m[0]
            for s in data["dates"]
            if (m := re.match(r"Before \d\d/\d\d/20\d\d at \d\d:\d\d \(Geneva Time\)", s))
        ]
        end = datetime.strptime(raw, "Before %d/%m/%Y at %H:%M (Geneva Time)").replace(
            tzinfo=ZoneInfo("Europe/Zurich")
        )
        # Keep complete conditions inside the field evidence limit.
        criteria = ""
        for line in sorted(dict.fromkeys(data["criteria"]), key=lambda s: "national of" in s):
            candidate = (criteria + " " + line).strip()
            if len(candidate) <= 280 and line.endswith((".", "!", "?")):
                criteria = candidate
        entry = make(title, raw, end, eligibility=criteria)
        entry.fields.update(data.get("section", {}))
        yield entry
    elif key == "amgen":
        (raw,) = data["dates"]
        end = datetime.strptime(raw.split(":")[1].strip(), "%d %B %Y").date()
        yield make(f"Amgen Scholars {end.year} — {title}", raw, end, "scholarship_grant")
    elif key == "gsoc":
        header, begin, deadline = data["timeline"]
        year = re.search(r"(20\d\d) Timeline", header)[1]

        def moment(line, suffix):
            value = re.search(
                r"([A-Za-z]+ \d+ - \d\d:\d\d UTC) GSoC contributor application " + suffix + "$",
                line,
            )[1]
            return datetime.strptime(year + " " + value, "%Y %B %d - %H:%M UTC").replace(
                tzinfo=ZoneInfo("UTC")
            )

        yield make(
            "Google Summer of Code " + year,
            deadline,
            moment(deadline, "deadline"),
            "open_source",
            start=moment(begin, "period begins"),
        )
    elif key == "doe":
        terms, opens, due = data["table"][:3]
        if (
            not (len(terms) == len(opens) == len(due) >= 2)
            or not terms[-1]
            or not due[0].startswith("Applications including recommendations Due")
            or "Application Opens" not in opens[0]
        ):
            raise ValueError("Unexpected internship calendar")
        programme = url.split("/")[-2].upper()
        if not terms[0].startswith(programme + " Internship Term"):
            raise ValueError("Programme mismatch")
        end = datetime.strptime(due[-1], "%B %d, %Y %I:%M %p ET").replace(
            tzinfo=ZoneInfo("America/New_York")
        )
        start = datetime.strptime(opens[-1], "%B %d, %Y").date()
        yield make(f"DOE {programme} Internship — {terms[-1]}", due[-1], end, start=start)
    elif key == "esa":
        rows = [row for row in data["table"][1:] if row[-1] == "Open"]
        for row, (link, label, *_) in zip(rows, data["links"], strict=True):
            parts = urlsplit(link)
            if (
                label != "Open"
                or parts.netloc != "education.esa.int"
                or parts.scheme != "https"
                or parts.query
                or parts.fragment
                or not re.fullmatch("/apply-for-[a-z0-9-]+/", parts.path)
            ):
                raise ValueError("Unexpected ESA programme link")
            raw = row[2]
            end = datetime.strptime(raw, "%d %B %Y, %H:%M CET").replace(
                tzinfo=ZoneInfo("Etc/GMT-1")
            )
            entry = make(row[1], raw, end, link=link)
            # Keep the course and cutoff next to the status cell. A bare
            # "Open" copied from another row cannot support a declaration.
            entry.fields.update(
                listing_status=" ".join(row),
                listing_period=row[0],
                listing_kind=row[3],
                listing_state=row[4],
            )
            yield entry


class ProgrammeAdapter:
    name = "programme"

    def entries(self, spec, text, base_url):
        try:
            result = list(entries_from(spec.id, base_url, facts(spec.id, text, base_url)))
        except (TypeError, IndexError, KeyError) as exc:
            raise ValueError("Unexpected programme layout") from exc
        if not result or len({e.url for e in result}) != len(result):
            raise ValueError("Programme list empty or duplicated")
        return result

    def detail(self, spec, text, url):
        raise ValueError("Use the official page itself as evidence")


def programme_detail(entry):
    return Parsed(entry.listing_url, title=entry.title, body=entry.fields["quote"])
