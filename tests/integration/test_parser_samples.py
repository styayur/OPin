"""Small authored listing fragments, isolated from the live fact ledger."""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from crawler.adapters import get_adapter
from crawler.sources import load_registry

CASES = json.loads(Path("tests/parser_samples.json").read_bytes())


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["source"])
def test_frozen_listing(case):
    spec = next(s for s in load_registry().enabled_sources() if s.id == case["source"])
    parser = get_adapter(spec.adapter)
    for _ in range(2):
        (row,) = parser.entries(spec, case["input"], spec.entry_urls[0])
        assert (
            dict(
                title=row.title,
                path=urlsplit(row.url).path,
                fields=row.fields,
                published=row.published,
            )
            == case["expected"]
        )
    assert not parser.entries(spec, "<article>Layout changed</article>", spec.entry_urls[0])
