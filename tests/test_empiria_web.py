"""Compare browser evidence switches with the same public API data and the Python engine."""

import json
import shutil
import subprocess
from pathlib import Path

from crawler.actionability import STRICT, coverage
from crawler.nexus import Index, Record, classify, moment


def check_switches(examples):
    node = shutil.which("node")
    assert node, "Install Node.js to compare browser evidence switches"
    keys = sorted(STRICT)
    cases = [
        [row.model_dump(), semantic, int(at.timestamp() * 1000), classify(row, at) == "verified"]
        for row, semantic, at in examples
    ]
    script = """
      require('./crawler/static/cognition.js');
      const [keys,cases] = JSON.parse(require('fs').readFileSync(0,'utf8'));
      const answers = cases.map(args=>{
        const checks = Cognition.coverage(...args);
        return keys.filter(k=>checks[k]);
      });
      process.stdout.write(JSON.stringify(answers));
    """
    passed = json.loads(
        subprocess.run(  # noqa: S603 - the runner is fixed and data is passed on stdin
            [node, "-e", script],
            input=json.dumps([keys, cases]).encode(),
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
    )
    for (row, semantic, at), flags in zip(examples, passed, strict=True):
        expected = coverage(row, semantic, at)
        assert set(flags) == {k for k in keys if expected[k]}, (row.id, at, flags)
    return passed


def test_published_evidence_switches():
    index = Index.read()
    extension = json.loads(Path("docs/api/v1/semantics.json").read_bytes())
    assert index.generated == extension["generated"]
    check_switches(
        [(row, extension["items"][row.id], moment(index.generated)) for row in index.items]
    )


def test_strict_switches_never_admit_expired_or_unsafe_evidence():
    observed = "2026-12-29T12:00:00Z"
    expires = "2026-12-29T13:00:00Z"
    row = Record(
        id="offline",
        source="offline",
        title="Offline notice",
        kind="grant",
        official=True,
        status="open",
        evidence={"declaration": "Now open"},
        url="https://example.org/notice",
        observed=observed,
        expires="2026-12-30T12:00:00Z",
    )
    required = dict(op="range", field="study_year", min=3, evidence="Year 3+", expires=expires)
    facts = [
        dict(field=key, value=value, expires=expires, locator="evidence.detail")
        for key, value in [
            ("cv", "Résumé"),
            ("stipend", "Monthly allowance"),
            ("application_fee", "No application fee"),
            ("apply_url", "https://applications.example.org/form"),
        ]
    ]
    semantic = dict(
        flags=[],
        excluded=[],
        materials=["Résumé"],
        funding=["Monthly allowance"],
        costs=["No application fee"],
        facts=facts,
        required=required,
    )
    at = moment(observed)
    examples = [
        (row, semantic, at),
        (row, semantic, moment(expires)),
        (row, semantic, moment("2026-12-29T11:59:59Z")),
        (row.model_copy(update={"status": "unavailable"}), semantic, at),
        (row.model_copy(update={"conflicts": ["status"]}), semantic, at),
        (row.model_copy(update={"official": False}), semantic, at),
    ]
    result = check_switches(examples)
    assert set(result[0]) == STRICT
    assert result[1:5] == [[], [], [], []]
    assert "requirements" in result[-1] and "actionable" not in result[-1]
    unknown = dict(op="unknown", field="applicant", evidence="Please check")
    examples = [
        (row, semantic | {"required": rule, "preferences": [required]}, at)
        for rule in [
            None,
            unknown,
            dict(op="if", args=[required, unknown]),
            dict(op="unrestricted", field="age", evidence="Any age"),
            required | {"conflict": True},
            required | {"evidence": "  "},
            required | {"observed": expires},
            dict(op="in", field="fee", values=["free"], evidence="No fee"),
        ]
    ]
    assert all(
        not {"requirements", "actionable"}.intersection(keys) for keys in check_switches(examples)
    )
    examples = [
        (row, semantic | {"facts": [facts[-1] | {"value": url}]}, at)
        for url in [
            "javascript:void(0)",
            "http://example.org/apply",
            "https://127.0.0.1/apply",
            "https://localhost/apply",
            "https://internal.local/",
            "https://x.y:8443/form",
            "https://user@example.org/",
            "https://example.org/invalid path",
        ]
    ]
    assert all("apply" not in flags for flags in check_switches(examples))
