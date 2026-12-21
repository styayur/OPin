"""Replay the private, checksum-pinned CIE sample without publishing or fetching."""

import argparse
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from crawler.adapters import get_adapter
from crawler.adapters.base import Entry
from crawler.record import build_record
from crawler.sources import load_registry

DIGEST = "564e07c179299082bf4538c49bb8755a61f26e1747f3237c774ecf3fb5e37ced"


def replay(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unreviewed sample bytes")
    spec = next(s for s in load_registry().enabled_sources() if s.id == "cie")
    url = "https://www.cie.org.cn/list_43/17101.html"
    parsed = get_adapter(spec.adapter).detail(spec, data.decode("utf8"), url)
    record = build_record(
        spec, Entry(url, ""), parsed, fetched_at=datetime(2026, 12, 18, tzinfo=UTC)
    )
    if (
        record.id != "cie-ea378b1e052b1d59"
        or str(record.registration_deadline) != "2027-02-22"
        or "第一批中国电子学会标准制修订项目提案" not in record.title
        or record.source.application_url is not None
        or "各分支机构" not in (record.eligibility.note or "")
    ):
        raise ValueError("CIE parser regression")
    print("CIE private fixture matched (offline only)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    replay(parser.parse_args().path)
