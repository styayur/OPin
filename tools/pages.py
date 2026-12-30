"""Prepare Pages from the checked tree and trusted refresh artifacts, without write access."""

import hashlib
import io
import json
import os
import shutil
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

from crawler.health import LEGACY_RECEIPTS, legacy_attempts
from crawler.publish import write_atomic
from tools.bundle import digest, verify
from tools.dispatch import REPO, gh
from tools.intake import registry
from tools.stage import assemble, check_fields, read

WORKFLOW = ".github/workflows/refresh.yml"
BRANCHES = ("main", "codex/nexus", "cognition/integration")
# Carry forward only data. Scripts, HTML and workflow code always come from the checkout.
STATE = (
    "api/v1/index.json",
    "api/v1/observations.json",
    "api/v1/changes.json",
    "data/opportunities.json",
    "data/status.json",
    "data/changes.json",
    "data/retired.json",
)


def accepted(run, branch):
    return (
        (run.get("head_repository") or {}).get("full_name") == REPO
        and run["head_branch"] == branch
        and run["path"] == WORKFLOW
        and (
            run["event"] == "workflow_dispatch" or (branch == "main" and run["event"] == "schedule")
        )
        and run["run_attempt"] == 1
    )


def artifacts(run_id):
    result = gh("api", f"repos/{REPO}/actions/runs/{int(run_id)}/artifacts")
    items = {item["name"]: item for item in result["artifacts"]}
    if len(items) != result["total_count"]:
        raise ValueError("Incomplete or ambiguous artifact list")
    return items


def unpack(item, paths, *, optional=False):
    """Read exact named members from an immutable artifact, never extract arbitrary paths."""
    if item["expired"] or item["size_in_bytes"] > 32_000_000:
        raise ValueError("Expired or oversized artifact")
    raw = gh("api", f"repos/{REPO}/actions/artifacts/{int(item['id'])}/zip", raw=True)
    if "sha256:" + hashlib.sha256(raw).hexdigest() != item["digest"]:
        raise ValueError("Artifact digest mismatch")
    with ZipFile(io.BytesIO(raw)) as z:
        names = set(z.namelist())
        if len(names) != len(z.infolist()) or sum(x.file_size for x in z.infolist()) > 64_000_000:
            raise ValueError("Ambiguous or oversized archive")
        for source, dest in paths.items():
            if source not in names and (
                optional is True or (isinstance(optional, set) and source in optional)
            ):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(source))


def seed_name(site):
    return "pages-state-" + digest(site / "api/v1/index.json")


def recover_feed_attempts(folder):
    """A preview may delay a request but cannot replace an older production observation."""
    endpoint = f"repos/{REPO}/actions/workflows/refresh.yml/runs"
    runs = gh("api", f"{endpoint}?status=completed&per_page=50")
    combined = {}
    recovered = set()
    approved = registry()
    for run in runs["workflow_runs"]:
        branch = run["head_branch"]
        if branch not in BRANCHES or branch in recovered or not accepted(run, branch):
            continue
        if run["display_title"] == "Deploy checked snapshot":
            continue
        run_id = int(run["id"])
        jobs = gh("api", f"repos/{REPO}/actions/runs/{run_id}/jobs")
        if not any(j["name"] == "aperture" and j["conclusion"] != "skipped" for j in jobs["jobs"]):
            continue
        target = folder / f"attempts-{run_id}.json"
        unpack(artifacts(run_id)["aperture-cadence"], {"aperture.json": target})
        for key, value in read(target).items():
            if key not in approved:
                continue
            if key not in combined or datetime.fromisoformat(value["attempted"]) > (
                datetime.fromisoformat(combined[key]["attempted"])
            ):
                combined[key] = value
        recovered.add(branch)
        print("Recovered feed attempt times from", branch, run_id)
    if not recovered:
        raise ValueError("No trusted feed checkpoints")
    write_atomic(folder / "aperture.json", json.dumps(combined))


def published(prior, branch):
    """A red workflow can still have published a checked partial update."""
    if prior.get("conclusion", "success") == "success":
        return True
    if branch != "main" or prior.get("conclusion") != "failure":
        return False
    jobs = gh("api", f"repos/{REPO}/actions/runs/{int(prior['id'])}/jobs")["jobs"]
    return all(
        [j["conclusion"] for j in jobs if j["name"] == name] == ["success"]
        for name in ("prepare-pages", "publish-pages")
    )


def resume(branch, site, base):
    shutil.copytree(site, base)
    # A new checked snapshot starts a new series. Ignore artifacts from other workflows,
    # branches, reruns or forks even if the artifact name matches.
    endpoint = f"repos/{REPO}/actions/workflows/refresh.yml/runs"
    runs = gh("api", f"{endpoint}?branch={branch}&status=completed&per_page=30")
    name = seed_name(site)
    for prior in runs["workflow_runs"]:
        if not accepted(prior, branch):
            continue
        if not published(prior, branch):
            continue
        items = artifacts(prior["id"])
        if name not in items:
            if any(key.startswith("pages-state-") for key in items):
                break
            if branch == "main":
                raise ValueError("Missing published snapshot")
            continue
        unpack(
            items[name],
            {key: base / key for key in (*STATE, LEGACY_RECEIPTS)},
            optional={LEGACY_RECEIPTS},
        )
        check_fields(read(base / "data/opportunities.json"))
        print("Recovered checked data from", prior["id"])
        return


def verify_legacy(batch, run, now):
    audit = batch["audit"]
    if (
        audit["run"] != str(run)
        or audit["build"] != os.environ["GITHUB_SHA"]
        or sorted(audit["sources"]) != sorted(batch["expected_sources"])
        or not now - timedelta(hours=2)
        <= datetime.fromisoformat(batch["started"])
        <= datetime.fromisoformat(batch["finished"])
        <= now
    ):
        raise ValueError("Stale or mismatched legacy collection")


def verify_batch(folder, run, now):
    """Every production feed attempt, including failures, needs an immutable receipt."""
    from tools.ledger import check_audit

    manifest = read(folder / "manifest")
    files = {p.stem: p for p in folder.glob("*.json")}
    if (
        manifest["run"] != str(run)
        or manifest["build"] != os.environ["GITHUB_SHA"]
        or manifest["receipts"] != {k: digest(path) for k, path in files.items()}
    ):
        raise ValueError("Missing or changed intake receipt")
    specs = registry()
    for key, file in files.items():
        receipt = read(file)
        at = datetime.fromisoformat(receipt["attempted"])
        if (
            not now - timedelta(hours=2) <= at <= now
            or receipt["audit"]["build"] != manifest["build"]
            or receipt["source"] != key
        ):
            raise ValueError("Stale or mismatched intake")
        if not receipt.get("error"):
            check_audit(receipt, specs[key][1])


def prepare(site, work, current, branch, *, snapshot, aperture, candidate):
    output = work / "site"
    if snapshot:
        shutil.copytree(site, output)
        verify(output)
    else:
        if not aperture and not candidate:
            raise ValueError("Both collection jobs failed")
        base = work / "base"
        resume(branch, site, base)
        inputs = artifacts(current)
        legacy, feeds = [], []
        if aperture:
            folder = work / "intake" / str(current)
            folder.mkdir(parents=True)
            unpack(
                inputs["aperture-review"],
                {f"dist/intake/{current}/{k}.json": folder / (k + ".json") for k in registry()}
                | {f"dist/intake/{current}/manifest": folder / "manifest"},
                optional=True,
            )
            if os.environ.get("GITHUB_RUN_ID") == str(current):
                verify_batch(folder, current, datetime.now(UTC))
            feeds.append(folder)
        if candidate or "cadence" in inputs:
            # Failed batches provide diagnostic counters only. They cannot refresh a record.
            checkpoint = work / "legacy"
            unpack(
                inputs["cadence"],
                {k: checkpoint / k for k in ("collection.json", "cadence.json")},
                optional=True,
            )
            prior_path = base / LEGACY_RECEIPTS
            batch = checkpoint / "collection.json"
            if batch.exists():
                if candidate and os.environ.get("GITHUB_RUN_ID") == str(current):
                    verify_legacy(read(batch), current, datetime.now(UTC))
                if candidate and any(not r["rolled_back"] for r in read(batch)["sources"]):
                    unpack(
                        inputs["review"], {"opportunities.json": checkpoint / "opportunities.json"}
                    )
                    legacy.append(checkpoint)
                latest = legacy_attempts(
                    read(prior_path) if prior_path.exists() else {},
                    checkpoint,
                    current,
                    inputs["cadence"]["digest"],
                    candidate,
                )
                write_atomic(prior_path, json.dumps(latest, sort_keys=True))
        assemble(base, output, legacy, feeds)
    check_fields(read(output / "data/opportunities.json"))
    for key in (*STATE, LEGACY_RECEIPTS):
        if key == LEGACY_RECEIPTS and not (output / key).exists():
            continue
        dest = work / "state" / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output / key, dest)
    return seed_name(site)


def main():
    branch = os.environ["GITHUB_REF_NAME"]
    current = int(os.environ["GITHUB_RUN_ID"])
    run = gh("api", f"repos/{REPO}/actions/runs/{current}")
    if (
        branch not in BRANCHES
        or not accepted(run, branch)
        or run["head_sha"] != os.environ["GITHUB_SHA"]
    ):
        raise ValueError("Unexpected workflow context")
    if sys.argv[1:] == ["--recover-feed-attempts"]:
        recover_feed_attempts(Path("dist/state"))
        return
    name = prepare(
        Path("docs"),
        Path("dist/pages"),
        current,
        branch,
        snapshot=os.getenv("SNAPSHOT") == "true",
        aperture=os.getenv("APERTURE") == "success",
        candidate=os.getenv("CANDIDATE") == "success",
    )
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf8") as output:
        print("state=" + name, file=output)


if __name__ == "__main__":
    main()
