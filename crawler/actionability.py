"""Evidence coverage at one instant. No user inputs or estimates of admission chances."""

from collections import Counter, defaultdict
from urllib.parse import urlsplit

from crawler.cognition import current_facets
from crawler.distribution import concentration, provider, regions
from crawler.nexus import classify, moment
from crawler.security.urls import validate_public_url

FACTS = {
    "cost": {"fee", "application_fee", "registration_fee", "tuition", "insurance", "accommodation"},
    "materials": {
        "cv",
        "transcript",
        "references",
        "statement",
        "proposal",
        "portfolio",
        "enrollment",
        "language",
        "id",
        "nomination",
        "photo",
        "motivation",
        "other",
        "material",
    },
    "funding_evidence": {
        "stipend",
        "travel",
        "housing_support",
        "grant",
        "scholarship",
        "funding",
        "award",
        "prize_pool",
        "funding_cap",
        "reimbursement",
        "salary",
        "living_allowance",
        "budget",
    },
}
STRICT = {*FACTS, "apply", "requirements", "actionable"}


def current(proof, now):
    return (not proof.get("observed") or moment(proof["observed"]) <= now) and (
        not proof.get("expires") or now < moment(proof["expires"])
    )


def obligations(rule, depth=0):
    """A condition that selects a branch is not itself an admission requirement."""
    if not rule or depth > 16:
        return
    if rule.get("args"):
        for i, child in enumerate(rule["args"]):
            if not (i == 0 and rule["op"] == "if"):
                yield from obligations(child, depth + 1)
    else:
        yield rule


def executable(rule, now):
    if (
        rule.get("conflict")
        or not rule.get("field")
        or rule["field"] in {"fee", "funding"}
        or not (rule.get("evidence") or "").strip()
        or not current(rule, now)
    ):
        return False
    return (rule["op"] == "in" and bool(rule.get("values"))) or (
        rule["op"] == "range" and (rule.get("min") is not None or rule.get("max") is not None)
    )


def application(facts):
    for fact in facts:
        if fact["field"] == "apply_url":
            try:
                validate_public_url(fact["value"], require_https=True)
            except ValueError:
                continue
            return fact["value"]
    return ""


def coverage(row, semantic, now):
    layer = classify(row, now)
    verified = layer == "verified"
    current_row = bool(
        row.observed
        and row.expires
        and moment(row.observed) <= now < moment(row.expires)
        and row.status != "unavailable"
        and not row.conflicts
    )
    clauses = list(obligations(semantic["required"]))
    calculable = current_row and any(executable(c, now) for c in clauses)
    terms = bool(semantic["required"] or row.evidence.get("eligibility"))
    actionable = verified and calculable
    facts = [f for f in semantic["facts"] if current_row and f["value"] and current(f, now)]
    fields = {f["field"] for f in facts}
    evidence = {
        k: bool(semantic[a] and fields & FACTS[k])
        for k, a in (("cost", "costs"), ("funding_evidence", "funding"), ("materials", "materials"))
    }
    apply = application(facts)
    flags, excluded = current_facets(row, semantic, now)
    personal = "individual" in flags and "individual" not in excluded
    complete = calculable and all(
        executable(c, now)
        or (
            c["op"] == "unrestricted"
            and c.get("evidence")
            and current(c, now)
            and not c.get("conflict")
        )
        for c in clauses
    )
    level = int(bool(row.title and row.url and row.organizer))
    if verified:
        level = 2
    if actionable:
        level = 3
        if apply and (personal or "individual" in excluded):
            level = 4
            if (
                complete
                and evidence["cost"]
                and evidence["materials"]
                and (row.deadline or "rolling" in fields)
            ):
                level = 5
    return dict(
        layer=layer,
        level=level,
        verified_open=verified,
        actionable=actionable,
        stated_eligibility=terms,
        requirements=calculable,
        explicit_individual=personal,
        undergraduate_path="bachelor" in flags and "bachelor" not in excluded,
        international_path="international" in flags and "international" not in excluded,
        organization_only="individual" in excluded,
        apply=bool(apply),
        verified_personal_actionable=actionable and personal,
        complete_conditions=complete,
        high_completeness=level >= 4,
        unknown=not complete and not row.conflicts and not any(c.get("conflict") for c in clauses),
        conflict=bool(row.conflicts or any(c.get("conflict") for c in clauses)),
        expired=bool(
            (row.expires and now >= moment(row.expires))
            or any(
                x.get("expires") and now >= moment(x["expires"])
                for x in [*semantic["facts"], *clauses]
            )
        ),
        fresh=current_row,
        **evidence,
    )


def grouped(index, semantics, now, *, details=False):
    """Consolidation precedes counting. A row contributes once per group, including unknown."""
    if now.tzinfo is None or len({r.id for r in index.items}) != len(index.items):
        raise ValueError("Use a zoned instant and unique consolidated IDs")
    if index.generated != semantics["generated"] or semantics["items"].keys() != {
        r.id for r in index.items
    }:
        raise ValueError("Different snapshots")
    totals = defaultdict(Counter)
    axes = defaultdict(lambda: defaultdict(Counter))
    opportunities = {}
    verified = []
    active = []
    for row in index.items:
        sem = semantics["items"][row.id]
        c = coverage(row, sem, now)
        if details:
            opportunities[row.id] = c
        if c["verified_open"]:
            verified.append(row)
        if c["layer"] != "archive":
            active.append(row)
        values = {k: int(v) for k, v in c.items() if type(v) is bool}
        values["n"] = 1
        for name, include in (
            ("all", True),
            ("active", c["layer"] != "archive"),
            ("verified", c["verified_open"]),
            ("actionable", c["actionable"]),
        ):
            if include:
                totals[name].update(values)
            elif not totals[name]:
                totals[name].update(dict.fromkeys(values, 0))
        subject = (
            "individual"
            if c["explicit_individual"]
            else ("institution" if c["organization_only"] else "unspecified")
        )
        groups = dict(
            kind=[row.kind],
            provider=[provider(row.source)],
            platform=[provider(row.source, True)],
            publisher=[row.organizer or "unspecified"],
            domain=[urlsplit(row.url).hostname],
            region=regions(row.location),
            discipline=sem["disciplines"] or ["unspecified"],
            applicant=[subject],
            layer=[c["layer"]],
            level=[str(c["level"])],
            eligibility=[
                "complete"
                if c["complete_conditions"]
                else "partial"
                if c["requirements"]
                else "unresolved"
                if c["stated_eligibility"]
                else "unstated"
            ],
        )
        for key, labels in groups.items():
            for label in set(labels):
                axes[key][label].update(values)
    report = dict(
        version=1,
        as_of=now.isoformat(),
        snapshot=index.generated,
        unit="one consolidated opportunity ID per cell; disciplines and regions may overlap",
        denominator="n in each group",
        totals=totals,
        cross=axes,
        concentration={
            k: {"provider": concentration(rows), "platform": concentration(rows, platform=True)}
            for k, rows in (("all", index.items), ("active", active), ("verified", verified))
        },
    )
    if details:
        report["items"] = opportunities
    return report
