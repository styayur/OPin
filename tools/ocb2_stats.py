"""OCB v2 metrics. Each event contributes its numerator and eligible denominator."""

from collections import Counter, defaultdict
from functools import cache
from math import comb
from random import Random

DECISIVE = {"met", "ineligible"}
UNRESOLVED = {"partial", "unknown"}


@cache
def exact(n, d):
    """Equal-tailed 95% Clopper-Pearson interval for one binary trial per group."""
    if not 0 <= n <= d <= 1000 or not d:
        raise ValueError("Expected 1..1000 binary trials")
    if n == 0:
        return 0.0, 1 - 0.025 ** (1 / d)
    if n == d:
        return 0.025 ** (1 / d), 1.0

    def invert(k, alpha):
        # Find p for which Pr[Binomial(d,p) <= k] = alpha.
        lo, hi = 0.0, 1.0
        coefficients = [comb(d, j) for j in range(k + 1)]
        for _ in range(48):
            mid = (lo + hi) / 2
            cdf = sum(c * mid**j * (1 - mid) ** (d - j) for j, c in enumerate(coefficients))
            if cdf > alpha:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    return invert(n - 1, 0.975), invert(n, 0.025)


@cache
def resample(groups):
    """Pairs bootstrap on whole notices. Fixed RNG for reproducible descriptive intervals."""
    rng = Random(20261230)  # noqa: S311 - reproducible statistics, no secrets
    draws = []
    for _ in range(999):
        n, d = 0, 0
        for hits, possible in rng.choices(groups, k=len(groups)):
            n += hits
            d += possible
        draws.append(n / d)
    draws.sort()
    return draws[24], draws[974]


def ratio(events):
    counts = defaultdict(Counter)
    for cluster, numerator, denominator in events:
        if not 0 <= numerator <= denominator:
            raise ValueError("Invalid ratio")
        if denominator:
            counts[cluster].update(n=int(numerator), d=int(denominator))
    pairs = tuple(sorted((x["n"], x["d"]) for x in counts.values()))
    n = sum(i for i, _ in pairs)
    d = sum(j for _, j in pairs)
    result = dict(
        n=n,
        d=d,
        value=n / d if d else None,
        clusters=len(pairs),
        low_support=len(pairs) < 30,
        ci95=None,
        method=None,
    )
    if not d:
        return result
    if d == len(pairs) and d <= 1000:
        result.update(method="exact_binomial", ci95=exact(n, d))
    elif all(hits * d == possible * n for hits, possible in pairs):
        # A percentile interval [1,1] is not informative. Supply the *different*
        # cluster-event bound explicitly, without treating profiles as independent.
        result.update(method="constant_cluster_ratios")
        if n in (0, d):
            result["cluster_event"] = "any_failure" if n else "any_success"
            result["cluster_event_ci95"] = exact(0, len(pairs))
    else:
        result.update(method="cluster_bootstrap", ci95=resample(pairs))
    return result


def metric(records, denominator, numerator):
    return ratio((r["cluster"], numerator(r), 1) for r in records if denominator(r))


def agrees(r):
    # A zero price is different from an absent boolean flag.
    return type(r["expected"]) is type(r["actual"]) and r["actual"] == r["expected"]


def retrieval(records):
    def positive(v):
        return v is not None and v is not False and v not in ("", [])

    events = [
        (r["cluster"], positive(r["expected"]), positive(r["actual"]), agrees(r)) for r in records
    ]
    return dict(
        precision=ratio((k, g and hit, p) for k, g, p, hit in events),
        recall=ratio((k, p and hit, g) for k, g, p, hit in events),
        f1=ratio((k, 2 * int(g and p and hit), int(g) + int(p)) for k, g, p, hit in events),
    )


def score(records, decisions=False):
    def all_rows(_):
        return True

    report = dict(
        notices=len({r["id"] for r in records}),
        clusters=len({r["cluster"] for r in records}),
        accuracy=metric(records, all_rows, agrees),
        evidence=metric(records, lambda r: r["linked"] is not None, lambda r: r["linked"]),
    )
    if not decisions:
        return {**report, **retrieval(records)}
    # Decision PR/F1 are specifically for the "met" class.
    report.update(
        retrieval(
            [
                {**r, "expected": r["expected"] == "met", "actual": r["actual"] == "met"}
                for r in records
            ]
        )
    )
    for name, gold, predicted in (
        ("determinate", None, DECISIVE),
        ("determinate_on_known", DECISIVE, DECISIVE),
        ("false_admission", {"ineligible"}, {"met"}),
        ("unsafe_admission", {"ineligible", "unknown", "partial", "conflict"}, {"met"}),
        ("unknown_admission", UNRESOLVED, {"met"}),
        ("false_exclusion", {"met"}, {"ineligible"}),
        ("unknown_retained", UNRESOLVED, UNRESOLVED),
        ("conflict_recognized", {"conflict"}, {"conflict"}),
    ):
        report[name] = metric(
            records,
            lambda r, g=gold: g is None or r["expected"] in g,
            lambda r, p=predicted: r["actual"] in p,
        )
    report["matrix"] = dict(Counter(r["expected"] + "/" + r["actual"] for r in records))
    return report


def stratify(records, *, decisions=False):
    groups = defaultdict(list)
    for r in records:
        groups["all"].append(r)
        for dimension in ("source", "language", "kind", "review", "split", "field"):
            if r.get(dimension):
                groups[dimension + "/" + r[dimension]].append(r)
    return {
        "groups": {k: score(rows, decisions) for k, rows in sorted(groups.items())},
        "errors": [r for r in records if not agrees(r) or r["linked"] is False],
    }
