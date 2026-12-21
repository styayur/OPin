import json
from hashlib import sha256

import pytest

from tools import dispatch


def remote(review="success", conclusion="success"):
    return dict(
        displayTitle="opin-test",
        headSha="abc",
        url="https://github.com/styayur/OPin/actions/runs/1",
        status="completed",
        conclusion=conclusion,
        jobs=[
            {
                "name": "preview-refresh / candidate",
                "steps": [
                    {"name": "Collect and build", "conclusion": "success"},
                    {"name": "Independent review", "conclusion": review},
                ],
            }
        ],
    )


@pytest.mark.parametrize("verdict", ["failure", "success", "cancelled"])
def test_interrupted_dispatch_resumes_without_reposting(tmp_path, monkeypatch, verdict):
    posts = []

    def fake_gh(*args, **kwargs):
        if args[0] == "workflow":
            posts.append(args)
            raise TimeoutError
        if args[0:2] == ("run", "list"):
            return [dict(displayTitle="opin-test", headSha="abc", databaseId=1)]
        if args[0:2] == ("run", "view"):
            return remote(verdict, verdict)
        if "pulls" in args[1]:
            head = dict(sha="abc", ref=dispatch.BRANCH, repo=dict(full_name=dispatch.REPO))
            return dict(head=head, state="open")
        if args[1].endswith("artifacts"):
            return {
                "artifacts": [
                    dict(name=n, id=n, digest="sha256:" + sha256(b"zip").hexdigest())
                    for n in ("cadence", "review")
                ]
            }
        return b"zip"

    monkeypatch.setattr(dispatch, "gh", fake_gh)
    with pytest.raises(TimeoutError):
        dispatch.track("opin-test", tmp_path)
    assert dispatch.track("opin-test", tmp_path) == int(verdict != "success")
    assert len(posts) == 1
    record = json.loads((tmp_path / "opin-test/run.json").read_bytes())
    assert record["review"] == verdict
    assert record["published"] is False
    (tmp_path / "opin-test/cadence.zip").write_bytes(b"tamper")
    with pytest.raises(ValueError, match="receipt"):
        dispatch.track("opin-test", tmp_path)


def test_missing_candidate_never_counts_as_reviewed():
    assert dispatch.result(dict(jobs=[], conclusion="success"))["review"] is None
