from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from tools.pages_probe import FILES, ORIGIN, manifest, probe


def test_checked_snapshot_includes_current_index_and_assets():
    expected = manifest(Path("docs"))
    assert len(expected) == len(FILES) == 28
    for name in ("index.html", "api/v1/index.json", "api/v1/semantics.json", "assets/nexus.js"):
        assert name in expected
    with pytest.raises(ValueError):
        probe(expected | {"https://example.org": "f" * 64}, pytest.fail)


@pytest.mark.parametrize("fault", ["timeout", "redirect", "stale"])
def test_one_consistent_pass_required_after_cache_fault(fault):
    expected = dict.fromkeys(FILES, sha256(b"current").hexdigest())
    calls = []

    def read(url):
        assert url.startswith(ORIGIN)
        calls.append(url)
        if len(calls) == 2:
            if fault == "timeout":
                raise httpx.ReadTimeout("temporary outage")
            if fault == "redirect":
                return httpx.Response(302, content=b"current")
            return httpx.Response(200, content=b"stale")
        return httpx.Response(200, content=b"current")

    assert probe(expected, read, delays=(0,))["status"] == "FAIL"
    calls.clear()
    result = probe(expected, read, delays=(0, 0))
    assert result["status"] == "PASS"
    assert len(result["history"]) == 2
    assert calls[0] == calls[2] == ORIGIN
    assert len(calls) == len(FILES) + 2
