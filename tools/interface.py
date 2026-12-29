"""Re-render only the UI of a checked public snapshot, retaining the original clock."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from crawler.availability import instant
from crawler.site import render_pages
from crawler.sources import load_registry
from crawler.storage.db import Database
from tools.bundle import verify
from tools.nexus import portal
from tools.refresh import restore
from tools.stage import check_fields, read


def rebuild(site):
    payload = read(site / "data/opportunities.json")
    check_fields(payload)
    with TemporaryDirectory() as temp:
        db = Database(Path(temp) / "render.db")
        try:
            restore(db, site, load_registry().enabled_sources())
            rows = [db.get_opportunity(row["id"]) for row in payload["items"]]
            render_pages(db, site, rows, instant(payload["generated_at"]))
        finally:
            db.close()
    portal(site)
    verify(site)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    rebuild(parser.parse_args().site)
