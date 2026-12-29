"""Prepare Pages from the checked tree and trusted refresh artifacts, without write access."""

import hashlib
import io
import os
import shutil
from pathlib import Path
from zipfile import ZipFile

from tools.bundle import digest, verify
from tools.dispatch import REPO, gh
from tools.intake import registry
from tools.stage import assemble, check_fields, read

WORKFLOW = ".github/workflows/refresh.yml"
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
        run["head_repository"]["full_name"] == REPO
        and run["head_branch"] == branch
        and run["path"] == WORKFLOW
        and run["event"] in {"workflow_dispatch", "schedule"}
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
            if optional and source not in names:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(source))


def seed_name(site):
    return "pages-state-" + digest(site / "api/v1/index.json")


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
        items = artifacts(prior["id"])
        if name not in items:
            if any(key.startswith("pages-state-") for key in items):
                break
            continue
        unpack(items[name], {key: base / key for key in STATE})
        check_fields(read(base / "data/opportunities.json"))
        print("Recovered checked data from", prior["id"])
        return


def prepare(site, work, current, branch, *, snapshot, aperture, candidate):
    output = work / "site"
    if snapshot:
        shutil.copytree(site, output)
        verify(output)
    else:
        base = work / "base"
        resume(branch, site, base)
        inputs = artifacts(current)
        legacy, feeds = [], []
        if aperture:
            folder = work / "intake" / str(current)
            folder.mkdir(parents=True)
            unpack(
                inputs["aperture-review"],
                {f"dist/intake/{current}/{k}.json": folder / (k + ".json") for k in registry()},
                optional=True,
            )
            feeds.append(folder)
        if candidate:
            folder = work / "legacy"
            batch = folder / "collection.json"
            unpack(inputs["cadence"], {"collection.json": batch}, optional=True)
            if batch.exists() and any(not r["rolled_back"] for r in read(batch)["sources"]):
                unpack(inputs["review"], {"opportunities.json": folder / "opportunities.json"})
                legacy.append(folder)
        if not aperture and not candidate:
            raise ValueError("Both collection jobs failed")
        assemble(base, output, legacy, feeds)
    check_fields(read(output / "data/opportunities.json"))
    for key in STATE:
        dest = work / "state" / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output / key, dest)
    return seed_name(site)


def main():
    branch = os.environ["GITHUB_REF_NAME"]
    current = int(os.environ["GITHUB_RUN_ID"])
    run = gh("api", f"repos/{REPO}/actions/runs/{current}")
    if (
        branch not in {"main", "codex/nexus"}
        or not accepted(run, branch)
        or run["head_sha"] != os.environ["GITHUB_SHA"]
    ):
        raise ValueError("Unexpected workflow context")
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
