"""Copy the pages a live run already read into data/fixtures for offline work.

Fixtures are named by the same URL hash the pipeline looks up, so a captured run
can be replayed with `opindex crawl --offline` without touching the network again.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crawler.config import DB_PATH, FIXTURES_DIR
from crawler.storage.db import Database


def main(only: str | None = None) -> int:
    if not DB_PATH.exists():
        print("no database yet — run `opindex crawl` first", file=sys.stderr)
        return 1
    db = Database(DB_PATH)
    try:
        # A maintenance script reads the documents table directly; the DB layer has no view for it.
        rows = db._conn.execute(
            "SELECT source_id, url, local_path FROM documents WHERE local_path IS NOT NULL "
            "ORDER BY source_id, url"
        ).fetchall()
    finally:
        db.close()

    written = 0
    for row in rows:
        if only and row["source_id"] != only:
            continue
        target = FIXTURES_DIR / row["source_id"] / Path(row["local_path"]).name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(row["local_path"], target)
        written += 1
    print(f"fixtures: {written} documents under {FIXTURES_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
