"""Reconstruct OCB v1 conference labels from the independent upstream Git tree.

Only the optional reproduction command needs PyYAML. Scoring never calls it or
loads YAML. No OPin module, API output, network access or executable upstream
code is needed here.
"""

import argparse
import csv
import re
from bisect import bisect_left
from datetime import date
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

REVISION = "d8c34bbb1f62458250f96b9b3601d7e58296b5f4"
DAY = date(2026, 12, 29)
FIELDS = ("file", "edition", "year", "subject", "acronym", "place", "rounds", "deadline")


def source_files(archive):
    if archive.stat().st_size > 32_000_000:
        raise ValueError("Oversize archive")
    files = {}
    digest = sha256()
    with ZipFile(archive) as source:
        if source.comment.decode("ascii") != REVISION:
            raise ValueError("Wrong upstream commit")
        for info in source.infolist():
            path = info.filename.partition("/")[2]
            if not re.fullmatch(r"conference/[^/]+/[^/]+\.yml", path):
                continue
            if info.file_size > 10_000 or len(files) >= 391 or path in files:
                raise ValueError("Unexpected YAML")
            files[path] = source.read(info)
    for path, raw in sorted(files.items()):
        digest.update(path.encode() + b"\0" + sha256(raw).digest())
    if digest.hexdigest() != "75c929eaf34632d9059f9e8002eb22433d013cdf413341a90872a1feef21b9f7":
        raise ValueError("Upstream content mismatch")
    return files


def reference(archive):
    import yaml

    labels = {}
    for path, raw in source_files(archive).items():
        # Keep scalar strings verbatim, including dates and identifiers.
        loader = yaml.BaseLoader(raw)
        try:
            series_rows = loader.get_single_data()
        finally:
            loader.dispose()
        for series in series_rows:
            for event in series["confs"]:
                if int(event["year"]) not in range(2025, 2029):
                    continue
                key = event["id"]
                if key in labels:
                    raise ValueError("Duplicate edition")
                rounds = [r["deadline"] for r in event["timeline"]]
                days = sorted(date.fromisoformat(d.split()[0]) for d in rounds if d != "TBD")
                position = bisect_left(days, DAY)
                labels[key] = (
                    path,
                    key,
                    event["year"],
                    series["sub"],
                    series["title"],
                    event.get("place", ""),
                    "|".join(rounds),
                    days[min(position, len(days) - 1)] if days else "",
                )
    if len(labels) != 992:
        raise ValueError("Incomplete upstream tree")
    return [labels[key] for key in sorted(labels)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = reference(args.archive)
    with args.output.open("x", encoding="utf8", newline="") as stream:
        csv.writer(stream, lineterminator="\n").writerows([FIELDS, *records])


if __name__ == "__main__":
    main()
