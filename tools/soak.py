"""Run a real-time, append-only acceptance session against a pinned local checkout."""

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from functools import partial
from http.client import HTTPConnection
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from crawler.agent import invoke
from crawler.nexus import Index, moment
from tools.dispatch import REPO, gh
from tools.nexus import verify

HOURS = 72
INTERVAL = 600
# Leave one extra interval between runs to account for runner setup and actual fetch times.
# The collector independently checks the real last attempt of each feed.
DISPATCH_SAMPLES = (144, 289, 434)
ROUTES = (
    "/",
    "/assets/nexus.js",
    "/api/v1/index.json",
    "/api/v1/changes.json",
    "/api/v1/openapi.json",
    "/api/v1/feed.xml",
    "/api/v1/calendar.ics",
    "/feed.xml",
    "/calendar.ics",
    "/data/opportunities.json",
)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def snapshot(port):
    hashes = {}
    connection = HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        for path in ROUTES:
            connection.request("GET", path)
            response = connection.getresponse()
            data = response.read()
            if response.status != 200 or not data:
                raise ValueError("Broken preview route " + path)
            if path == "/api/v1/index.json":
                index = Index.model_validate_json(data)
            hashes[path] = hashlib.sha256(data).hexdigest()
    finally:
        connection.close()
    verify(Path("docs"))
    hits = invoke(index, "search", {"q": "实习", "limit": 1})
    (item,) = hits["items"]
    invoke(index, "eligibility", {"id": item["id"], "profile": {"age": 21}})
    invoke(index, "verify_source", {"id": item["id"]})
    if not invoke(index, "deadlines", {"limit": 1})["items"]:
        raise ValueError("Missing deadlines")
    return dict(
        hashes=hashes,
        version=index.generated,
        verified=invoke(index, "search", {"layer": "verified", "limit": 1})["total"],
    )


def append(path, record):
    with path.open("a", encoding="utf8", newline="\n") as stream:
        stream.write(json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def assess(rows):
    if not rows:
        return dict(status="PENDING", hours=0)
    previous = rows[0]
    for i, row in enumerate(rows):
        interval = (moment(row["utc"]) - moment(previous["utc"])).total_seconds()
        elapsed = row["elapsed"] - previous["elapsed"]
        if (
            row.get("error")
            or row["sequence"] != i
            or row["hashes"] != rows[0]["hashes"]
            or row["commit"] != rows[0]["commit"]
            or interval < 0
            or elapsed < 0
            or max(interval, elapsed) > 2 * INTERVAL
            or abs(interval - elapsed) > 60
        ):
            return dict(status="INTERRUPTED", sequence=i)
        previous = row
    span = (moment(previous["utc"]) - moment(rows[0]["utc"])).total_seconds()
    seconds = min(span, previous["elapsed"] - rows[0]["elapsed"])
    return dict(
        status="DURATION_MET" if seconds >= HOURS * 3600 else "RUNNING",
        hours=round(seconds / 3600, 4),
        samples=len(rows),
        started=rows[0]["utc"],
        latest=previous["utc"],
        commit=previous["commit"],
    )


def remote(folder, sequence, commit):
    """Only the new feeds use this dispatch. The main cron owns Horizon collection."""
    # A ticket is reserved before submitting a request. Ambiguous writes require reconciliation.
    batch = sum(sequence >= tick for tick in DISPATCH_SAMPLES)
    events = folder / "actions.jsonl"
    run_list = gh(
        "run",
        "list",
        "-R",
        REPO,
        "-w",
        "refresh.yml",
        "-L",
        "28",
        "--json",
        "databaseId,headSha,headBranch,conclusion,status,createdAt",
    )
    append(events, dict(utc=datetime.now(UTC).isoformat(), runs=run_list))
    if not batch or any(x["status"] != "completed" for x in run_list):
        return
    head = gh("api", f"repos/{REPO}/commits/codex/nexus")
    if head["sha"] != commit:
        return
    ticket = folder / f"dispatch-{batch}.jsonl"
    if ticket.exists():
        return
    append(ticket, dict(utc=datetime.now(UTC).isoformat(), state="requested", commit=commit))
    result = gh("workflow", "run", "refresh.yml", "-R", REPO, "--ref", "codex/nexus", raw=True)
    append(
        ticket,
        dict(utc=datetime.now(UTC).isoformat(), state="submitted", run=result.decode().strip()),
    )


def run(folder, commit, dispatch):
    folder.mkdir(parents=True, exist_ok=False)
    log = folder / "samples.jsonl"
    start = time.monotonic()
    rows = []
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory="docs")) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            while True:
                seq = len(rows)
                row = dict(
                    sequence=seq,
                    commit=commit,
                    utc=datetime.now(UTC).isoformat(),
                    elapsed=time.monotonic() - start,
                )
                try:
                    row.update(snapshot(server.server_port))
                except Exception as exc:
                    row["error"] = type(exc).__name__
                append(log, row)
                rows.append(row)
                status = assess(rows)
                poll_remote = seq % 6 == 0 or seq in DISPATCH_SAMPLES
                if dispatch and poll_remote and status["status"] != "INTERRUPTED":
                    try:
                        remote(folder, seq, commit)
                    except Exception as exc:
                        append(
                            folder / "actions.jsonl",
                            dict(utc=datetime.now(UTC).isoformat(), error=type(exc).__name__),
                        )
                if status["status"] == "INTERRUPTED" or (
                    status["status"] == "DURATION_MET"
                    and (not dispatch or seq >= DISPATCH_SAMPLES[-1])
                ):
                    append(folder / "outcome.jsonl", status)
                    return int(status["status"] != "DURATION_MET")
                time.sleep(max(0, INTERVAL * (seq + 1) - (time.monotonic() - start)))
        finally:
            server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dispatch", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args()
    if args.status:
        samples = [
            json.loads(line) for line in (args.folder / "samples.jsonl").read_bytes().splitlines()
        ]
        result = assess(samples)
        if (
            result["status"] == "RUNNING"
            and (datetime.now(UTC) - moment(result["latest"])).total_seconds() > 2 * INTERVAL
        ):
            result["status"] = "STALE"
        print(json.dumps(result))
    else:
        import shutil
        import subprocess

        git = shutil.which("git")
        if not git or subprocess.check_output(  # noqa: S603
            [git, "status", "--porcelain", "--untracked-files=no"]
        ):
            raise ValueError("Use a clean pinned checkout")
        revision = subprocess.check_output([git, "rev-parse", "HEAD"]).decode().strip()  # noqa: S603
        raise SystemExit(run(args.folder, revision, args.dispatch))
