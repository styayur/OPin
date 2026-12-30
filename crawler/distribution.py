"""Publish population counts and separate actionable conditions from discovery facets."""

import re
from collections import Counter, defaultdict

from crawler.cognition import current_facets
from crawler.nexus import moment

# Providers submit their own vacancies. An additional platform view shows shared infrastructure.
FAMILIES = {
    "utokyo-amgen": "amgen",
    "simpler-grants": "us-grants",
    "grants-gov": "us-grants",
    "grants-rss": "us-grants",
    "erasmus-guide": "erasmus-mundus",
    "nlnet-guide": "nlnet",
}

REGIONS = {
    "united states": "US",
    "united states of america": "US",
    "us": "US",
    "usa": "US",
    "canada": "CA",
    "can": "CA",
    "united kingdom": "GB",
    "uk": "GB",
    "netherlands": "NL",
    "the netherlands": "NL",
    "nl": "NL",
    "singapore": "SG",
    "saudi arabia": "SA",
    "china": "CN",
    "hong kong": "HK",
    "japan": "JP",
    "south korea": "KR",
    "republic of korea": "KR",
    "germany": "DE",
    "australia": "AU",
    "brazil": "BR",
    "italy": "IT",
    "belgium": "BE",
    "denmark": "DK",
    "greece": "GR",
    "france": "FR",
    "ireland": "IE",
    "sweden": "SE",
    "mexico": "MX",
    "poland": "PL",
    "austria": "AT",
    "spain": "ES",
    "new zealand": "NZ",
    "switzerland": "CH",
    "india": "IN",
    "serbia": "RS",
    "cyprus": "CY",
    "taiwan": "TW",
    "israel": "IL",
}


def regions(location):
    """Only count explicit place names. CA, for example, can be a state or a country."""
    labels = {part.strip().casefold() for part in re.split("[,;|/]", location)}
    return {REGIONS[k] for k in labels & REGIONS.keys()} or {"unspecified"}


def provider(key, platform=False):
    if platform:
        if key.startswith("board-"):
            return "greenhouse"
        if key.startswith("lever-"):
            return "lever"
    return FAMILIES.get(key, key)


def concentration(rows, *, platform=False):
    counts = Counter(provider(r.source, platform) for r in rows)
    n = len(rows)
    return {
        "n": n,
        "providers": len(counts),
        "counts": counts,
        "shares": {key: round(v / n, 8) for key, v in counts.items()},
        "hhi": round(sum(v * v for v in counts.values()) / (n * n), 8) if n else None,
        **{
            f"top{k}": round(sum(v for _, v in counts.most_common(k)) / n, 8) if n else None
            for k in (1, 4, 10)
        },
    }


def leaves(rule):
    if not rule:
        return
    if "args" in rule:
        for child in rule["args"]:
            yield from leaves(child)
    else:
        yield rule


def population(index, semantics):
    """All metrics describe this snapshot, never a user's profile or the present time."""
    now = moment(index.generated)
    active = [r for r in index.items if r.layer != "archive"]
    subsets = {
        "all": index.items,
        "active": active,
        "verified": [r for r in active if r.layer == "verified"],
    }
    by_source = defaultdict(Counter)
    by_kind = defaultdict(Counter)
    combined = Counter()
    fields = Counter()
    tags = Counter()
    subjects = Counter()
    locations = Counter()
    geography = Counter()
    projected = Counter()
    for r in active:
        s = semantics["items"][r.id]
        subjects.update(s["disciplines"] or ["unspecified"])
        locations[r.location.casefold() or "unspecified"] += 1
        geography.update(regions(r.location))
        projected.update({f["field"] for f in s["facts"]})
        tags.update(s["flags"])
        supported, excluded = current_facets(r, s, now)
        constraints = list(leaves(s["required"]))
        # A field with an unparsed note or stale evidence cannot support a current verdict.
        valid = bool(
            r.observed
            and r.expires
            and moment(r.observed) <= now < moment(r.expires)
            and r.status != "unavailable"
            and not r.conflicts
        )
        actionable = {
            c["field"]
            for c in constraints
            if c["op"] in {"in", "range"}
            and valid
            and c.get("evidence")
            and not c.get("conflict")
            and (not c.get("observed") or moment(c["observed"]) <= now)
            and (not c.get("expires") or now < moment(c["expires"]))
        }
        fields.update(actionable)
        listed = bool(r.evidence.get("eligibility") or s["required"])
        scores = dict(
            n=1,
            any_rule=int(bool(r.rules)),
            any_semantic_field=int(bool(s["facts"])),
            any_condition_or_preference=int(listed or bool(s["preferences"])),
            stated_eligibility=int(listed),
            actionable_required=int(bool(actionable)),
            explicit_individual=int("individual" in supported),
            organization_only=int("individual" in excluded),
            bachelor_path=int("bachelor" in supported),
            funding_evidence=int("funded" in supported),
            costs=int(bool(s["costs"])),
            materials=int(bool(s["materials"])),
            deadline=int(bool(r.deadline)),
            topic=int(bool(s["disciplines"])),
            location=int(bool(r.location)),
            fresh=int(valid),
        )
        by_source[r.source].update(scores)
        by_kind[r.kind].update(scores)
        combined.update(scores)
    return {
        "concentration": {key: concentration(rows) for key, rows in subsets.items()},
        "platform_concentration": {
            key: concentration(rows, platform=True) for key, rows in subsets.items()
        },
        "health": Counter(
            s.get("health", {}).get("state", "unmeasured") for s in index.sources.values()
        ),
        "active_coverage": {
            "counts": combined,
            "by_source": dict(by_source),
            "by_kind": dict(by_kind),
            "semantic_by_field": projected,
            "required_by_field": fields,
            "countries_and_regions": geography,
            "flags": tags,
            "disciplines": subjects,
            "locations": locations,
        },
    }
