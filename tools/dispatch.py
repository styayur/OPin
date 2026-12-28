"""Submit one Discovery run per ticket, resume after interruptions and verify receipts."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from crawler.publish import write_atomic

REPO = "styayur/OPin"
BRANCH = "codex/discovery"


def gh(*args, raw=False):
    binary = shutil.which("gh")
    if not binary:
        raise RuntimeError("gh missing")
    # Retry reads only. The server may already have accepted a failed dispatch.
    read = args[0] == "api" or args[:2] in {("run", "view"), ("run", "list")}
    for delay in (3, 10, 30, None):
        try:
            data = subprocess.run(  # noqa: S603
                [binary, *args], check=True, capture_output=True, timeout=90
            ).stdout
            return data if raw else json.loads(data)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if not read or delay is None:
                raise
            time.sleep(delay)


def result(run):
    jobs = [j for j in run["jobs"] if j["name"].endswith("/ candidate")]
    steps = {s["name"]: s["conclusion"] for j in jobs for s in j["steps"]}
    return {
        "workflow": run["conclusion"],
        "build": steps.get("Collect and build"),
        "review": steps.get("Automated evidence regression", steps.get("Independent review")),
        "published": False,
    }


def receipts(folder, run_id):
    endpoint = f"repos/{REPO}/actions/runs/{run_id}/artifacts"
    checked = {}
    for item in gh("api", endpoint)["artifacts"]:
        name = item["name"]
        if name not in {"review", "cadence"}:
            continue
        target = folder / (name + ".zip")
        if not target.exists():
            data = gh("api", f"repos/{REPO}/actions/artifacts/{item['id']}/zip", raw=True)
            if "sha256:" + hashlib.sha256(data).hexdigest() != item["digest"]:
                raise ValueError("Archive digest mismatch")
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        if "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest() != item["digest"]:
            raise ValueError("Local receipt mismatch")
        checked[name] = item["digest"]
    return checked


def track(ticket, folder, timeout=2800):
    if not re.fullmatch(r"opin-[a-z0-9-]{1,60}", ticket):
        raise ValueError("Invalid ticket")
    folder = folder / ticket
    folder.mkdir(parents=True, exist_ok=True)
    state = folder / "run.json"
    started = time.monotonic()
    if not state.exists():
        pr = gh("api", f"repos/{REPO}/pulls/5")
        head = pr["head"]
        if pr["state"] != "open" or head["ref"] != BRANCH or head["repo"]["full_name"] != REPO:
            raise ValueError("PR no longer on preview branch")
        # Exclusive create before dispatch. An ambiguous POST must never be replayed.
        with state.open("x") as stream:
            json.dump({"ticket": ticket, "sha": head["sha"]}, stream)
        gh(
            "workflow",
            "run",
            "ci.yml",
            "-R",
            REPO,
            "--ref",
            BRANCH,
            "-f",
            "refresh=true",
            "-f",
            f"ticket={ticket}",
            raw=True,
        )
    record = json.loads(state.read_bytes())

    def save():
        write_atomic(state, json.dumps(record, indent=2))

    while time.monotonic() - started < timeout:
        if "id" not in record:
            runs = gh(
                "run",
                "list",
                "-R",
                REPO,
                "-w",
                "ci.yml",
                "-b",
                BRANCH,
                "-e",
                "workflow_dispatch",
                "--json",
                "databaseId,displayTitle,headSha",
            )
            matches = [r for r in runs if r["displayTitle"] == ticket]
            if not matches:
                if time.monotonic() - started > 150:
                    raise TimeoutError("Dispatch unconfirmed. Reconcile ticket before retry")
                time.sleep(8)
                continue
            (match,) = matches
            if match["headSha"] != record["sha"]:
                raise ValueError("PR head changed during dispatch")
            record["id"] = match["databaseId"]
            save()
        run = gh(
            "run",
            "view",
            str(record["id"]),
            "-R",
            REPO,
            "--json",
            "status,conclusion,jobs,headSha,url,displayTitle",
        )
        if run["headSha"] != record["sha"] or run["displayTitle"] != ticket:
            raise ValueError("Unrelated workflow")
        record.update(status=run["status"], url=run["url"])
        save()
        if run["status"] == "completed":
            summary = result(run)
            record.update(summary)
            save()
            record["verified"] = receipts(folder, record["id"])
            save()
            print(json.dumps(record))
            return int(
                any(summary[k] != "success" for k in ("workflow", "build", "review"))
                or set(record["verified"]) != {"cadence", "review"}
            )
        time.sleep(15)
    raise TimeoutError("Resume with the same ticket")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ticket")
    parser.add_argument("--earliest", type=datetime.fromisoformat)
    parser.add_argument("--cli-directory", type=Path)
    args = parser.parse_args()
    if args.earliest and datetime.now(UTC) < args.earliest:
        raise SystemExit(2)
    if args.cli_directory:
        os.environ["PATH"] = (
            str(args.cli_directory.resolve(strict=True)) + os.pathsep + os.environ["PATH"]
        )
    os.environ["GH_PROMPT_DISABLED"] = "1"
    if not re.fullmatch(r"opin-[a-z0-9-]{1,60}", args.ticket):
        parser.error("invalid ticket")
    root = Path("dist/runs")
    log = root / args.ticket / "scheduler.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf8") as stream:
        print(datetime.now(UTC).isoformat(), "started", file=stream, flush=True)
        try:
            code = track(args.ticket, root)
        except Exception as exc:
            if isinstance(exc, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
                stage = " ".join(exc.cmd[1:2] if exc.cmd[1] == "api" else exc.cmd[1:3])
                print("gh", stage, getattr(exc, "returncode", "timeout"), file=stream)
            print(datetime.now(UTC).isoformat(), type(exc).__name__, file=stream)
            raise
        print(datetime.now(UTC).isoformat(), "exit", code, file=stream)
    raise SystemExit(code)
