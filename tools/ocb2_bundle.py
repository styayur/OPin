"""Build the offline OCB v2 source and evidence package from an explicit allowlist."""

import argparse
import io
import json
import re
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from tools.ocb2_inputs import PINS, ROOT, SUPPLEMENT
from tools.ocb_v2 import run, verify_snapshot

BASE = ROOT.parents[2]
FOLDER = ROOT.relative_to(BASE).as_posix()
# Only package the evaluation entry points, their runtime modules and the
# pinned observations. No raw cache, personal profile, local config or live API.
CRAWLER = """
__init__ actionability availability brand campus cognition config continuity contract
details distribution eligibility facts health nexus programmes publish receipts
record site sources summer tokyo
adapters/__init__ adapters/base adapters/html adapters/markdown adapters/programmes
extraction/__init__ extraction/dates extraction/fields extraction/textnorm
models/__init__ models/opportunity models/source
security/__init__ security/client security/network security/urls
storage/__init__ storage/db sydney
""".split()
TOOLS = "intake nexus ledger ocb2_inputs ocb2_census ocb2_stats ocb_v2 ocb2_bundle".split()
FILES = (
    "LICENSE",
    "pyproject.toml",
    "uv.lock",
    "docs/ccfddl-license.md",
    "tests/test_ocb_v2.py",
    *(f"crawler/{name}.py" for name in CRAWLER),
    *(f"tools/{name}.py" for name in TOOLS),
    *(
        f"{FOLDER}/{name}"
        for name in (*PINS, *SUPPLEMENT, "NOTICE.md", "METHOD.md", "first-run.json")
    ),
)
PRIVATE = re.compile(rb"(?i)(?:file:[/]{2}|[\\/](?:workspace|home|users|tmp)[\\/]|[a-z]:\\\\)")
MAIL = re.compile(rb"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9_.-]+\.[a-zA-Z]{2,}")


def encode(report):
    return (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def archive(entries):
    """Return deterministic bytes, failing on local paths and unreviewed addresses."""
    buffer = io.BytesIO()
    checksums = []
    with ZipFile(buffer, "w") as bundle:
        for name, value in sorted(entries.items()):
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", name) or any(
                part in {".", ".."} for part in name.split("/")
            ):
                raise ValueError("Invalid package member")
            addresses = MAIL.findall(value)
            if name == "crawler/brand.py":
                # Project public contact already in the source distribution.
                addresses = [a for a in addresses if a != b"opportunity-index" + b"@proton.me"]
            if PRIVATE.search(value) or addresses:
                raise ValueError(f"Review package content in {name}")
            checksums.append(f"{sha256(value).hexdigest()}  {name}\n")
            bundle.writestr(ZipInfo(name), value, compress_type=ZIP_DEFLATED, compresslevel=9)
        bundle.writestr(ZipInfo("SHA256SUMS"), "".join(checksums))
    return buffer.getvalue()


def build(index=None, first=None):
    report = run()
    if report["status"] != "PASS":
        raise ValueError("Run tools.ocb_v2 first and inspect failed checks")
    entries = {"report.json": encode(report)}
    for name in FILES:
        path = BASE / name
        if path.resolve() != path:
            raise ValueError(f"Unexpected symlink in {name}")
        entries[name] = path.read_bytes().replace(b"\r\n", b"\n")
    entries["README.md"] = (
        "# OPin Cognition Benchmark v2\n\n"
        "从解压目录使用 Python 3.12 至 3.15 和已安装的 OPin 依赖执行 "
        "`python -m tools.ocb_v2 --out replay.json --gate`。\n\n"
        "安装与离线复验步骤、指标定义及局限见[方法说明](benchmarks/ocb/v2/METHOD.md)。"
        "原始证据按[来源条款](benchmarks/ocb/v2/NOTICE.md)处理。"
        "程序使用 [AGPL-3.0-only](LICENSE)。各上游保留相应权利。\n"
    ).encode()
    if first is not None:
        payload = first.read_bytes()
        expected = json.loads(entries[FOLDER + "/first-run.json"])["full_report_sha256"]
        if sha256(payload).hexdigest() != expected:
            raise ValueError("First report digest mismatch")
        entries["first.json"] = payload
    if index is not None:
        comparison = verify_snapshot(index)
        if comparison["census_status"] != "PASS":
            raise ValueError("Independent census differs from snapshot")
        entries["candidate-audit.json"] = encode(comparison)
    return archive(entries)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--index", type=Path, help="Optionally include the independent audit only")
    cli.add_argument("--first", type=Path, help="Optionally include the original full run")
    args = cli.parse_args()
    payload = build(args.index, args.first)
    with args.out.open("xb") as target:
        target.write(payload)
    print(sha256(payload).hexdigest(), args.out.name)


if __name__ == "__main__":
    main()
