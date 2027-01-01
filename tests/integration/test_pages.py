import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from tools import pages


def run_info():
    return {
        "id": 19,
        "event": "schedule",
        "run_attempt": 1,
        "path": ".github/workflows/refresh.yml",
        "head_branch": "main",
        "head_repository": {"full_name": "styayur/OPin"},
    }


@pytest.mark.parametrize(
    "altered",
    [
        {"head_branch": "codex/nexus"},
        {"event": "pull_request"},
        {"run_attempt": 2},
        {"head_repository": {"full_name": "other/OPin"}},
        {"path": ".github/workflows/ci.yml"},
    ],
)
def test_history_rejects_untrusted_or_ambiguous_runs(altered):
    assert pages.accepted(run_info(), "main")
    assert not pages.accepted(run_info() | altered, "main")


def archive(files):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for name, raw in files.items():
            z.writestr(name, raw)
    data = buf.getvalue()
    return data, {
        "id": 5,
        "expired": False,
        "size_in_bytes": len(data),
        "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
    }


def test_only_named_members_of_matching_artifacts(tmp_path, monkeypatch):
    raw, metadata = archive({"../bad": b"bad", "file": b"ok"})
    monkeypatch.setattr(pages, "gh", lambda *a, **kw: raw)
    path = tmp_path / "state" / "file"
    for changed in [{"digest": "different"}, {"expired": True}, {"size_in_bytes": 99_000_000}]:
        with pytest.raises(ValueError):
            pages.unpack(metadata | changed, {"file": path})
        assert not path.exists()
    pages.unpack(metadata, {"file": path})
    assert path.read_bytes() == b"ok"
    assert not (tmp_path / "bad").exists()


def test_pages_snapshot_and_following_refresh(tmp_path, monkeypatch):
    docs = Path("docs")
    k = pages.prepare(
        docs, tmp_path / "restore", 20, "main", snapshot=True, candidate=False, aperture=False
    )
    assert k == pages.seed_name(docs)
    src = tmp_path / "restore" / "state"
    assert all((src / f).read_bytes() == (docs / f).read_bytes() for f in pages.STATE)
    previous, item = archive(
        {
            **{f: (src / f).read_bytes() for f in pages.STATE},
            "assets/nexus.js": b"untrusted",
        }
    )
    # An empty intake is a normal outcome of a run where no feed is due.
    empty, feed = archive({"docs/api/v1/index.json": b"ignored"})
    feed["id"] = 6
    calls = []

    def get(_cmd, url, **kwargs):
        if "runs?" in url:
            return {"workflow_runs": [run_info()]}
        assert kwargs["raw"]
        calls.append(url)
        return previous if url.endswith("/5/zip") else empty

    monkeypatch.setattr(pages, "gh", get)
    monkeypatch.setattr(
        pages, "artifacts", lambda n: {k: item} if n == 19 else {"aperture-review": feed}
    )
    next_ = tmp_path / "next"
    pages.prepare(docs, next_, 21, "main", snapshot=False, aperture=True, candidate=False)
    assert len(calls) == 2
    assert (next_ / "site/assets/nexus.js").read_bytes() == (docs / "assets/nexus.js").read_bytes()
    for relative in ("index.html", "assets/nexus.css", "assets/style.css", "assets/app.js"):
        assert (next_ / "site" / relative).read_bytes() == (docs / relative).read_bytes()
    assert (next_ / "state/api/v1/observations.json").read_bytes() == (
        src / "api/v1/observations.json"
    ).read_bytes()
    before, after = (
        json.loads((d / "api/v1/index.json").read_bytes()) for d in (src, next_ / "state")
    )

    def by_id(data):
        return {r["id"]: r["observed"] for r in data["items"]}

    assert by_id(before) == by_id(after)


def test_ui_only_rebuild_preserves_public_data(tmp_path):
    import shutil

    from tools.interface import rebuild

    docs = Path("docs")
    site = tmp_path / "ui"
    shutil.copytree(docs, site)
    (site / "assets/nexus.js").write_text("stale", encoding="utf8")
    (site / "assets/style.css").write_text("stale", encoding="utf8")
    (site / "index.html").write_text("stale", encoding="utf8")
    rebuild(site)
    for path in docs.rglob("*"):
        if path.is_file():
            relative = path.relative_to(docs)
            assert (site / relative).read_bytes() == path.read_bytes(), relative


def test_all_pages_define_the_same_self_contained_icon():
    import re
    from urllib.parse import unquote

    icons = set()
    for page in Path("docs").rglob("*.html"):
        markup = page.read_text(encoding="utf-8")
        matches = re.findall(r'<link rel="icon" type="image/svg\+xml" href="([^"]+)">', markup)
        assert len(matches) == 1, page
        assert matches[0].startswith("data:image/svg+xml,")
        assert "img-src 'self' data:" in markup
        icons.add(unquote(matches[0].split(",", 1)[1]))
    assert len(icons) == 1
    assert icons.pop().endswith("</svg>")
