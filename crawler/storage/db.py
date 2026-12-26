"""SQLite persistence. Standard library only.

Three kinds of state live here and must not be conflated:

* ``documents``  — what we fetched, for conditional GET and change detection.
* ``opportunities`` — the validated, canonical records that feed publishing.
* ``change_log`` / ``quarantine`` — the audit trail and the non-publishable pile.

Raw page bytes are written to ``data/private/pages/`` and never exported; the
database only references them.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from crawler.config import SCHEMA_VERSION, ensure_dirs
from crawler.models.opportunity import Opportunity, comparable

SCHEMA_VERSIONS = {
    1: """
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

    CREATE TABLE sources (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 0,
        source_type TEXT NOT NULL DEFAULT 'unknown',
        grade TEXT NOT NULL DEFAULT 'unknown',
        adapter TEXT,
        health TEXT NOT NULL DEFAULT 'unknown',
        last_run_at TEXT,
        last_error TEXT,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        review_status TEXT NOT NULL DEFAULT 'pending',
        updated_at TEXT
    );

    CREATE TABLE documents (
        url TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        status INTEGER,
        content_hash TEXT,
        etag TEXT,
        last_modified TEXT,
        fetched_at TEXT,
        media_type TEXT,
        byte_size INTEGER,
        error TEXT,
        local_path TEXT
    );

    CREATE TABLE opportunities (
        id TEXT PRIMARY KEY,
        canonical_json TEXT NOT NULL,
        schema_version INTEGER NOT NULL,
        title TEXT NOT NULL,
        title_norm TEXT NOT NULL,
        categories TEXT NOT NULL,
        primary_source TEXT NOT NULL,
        canonical_url TEXT NOT NULL,
        status TEXT NOT NULL,
        grade TEXT NOT NULL,
        publishable INTEGER NOT NULL DEFAULT 0,
        deadline TEXT,
        deadline_kind TEXT,
        published_on TEXT,
        content_hash TEXT,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_op_deadline ON opportunities(deadline);
    CREATE INDEX idx_op_publish ON opportunities(publishable, deadline);
    CREATE INDEX idx_op_title_norm ON opportunities(title_norm);

    CREATE TABLE opportunity_sources (
        opportunity_id TEXT NOT NULL,
        source_id TEXT NOT NULL,
        canonical_url TEXT NOT NULL,
        application_url TEXT,
        first_seen_at TEXT,
        last_seen_at TEXT,
        PRIMARY KEY (opportunity_id, canonical_url)
    );

    CREATE TABLE evidence (
        opportunity_id TEXT NOT NULL,
        field TEXT NOT NULL,
        source_url TEXT NOT NULL,
        observed_at TEXT,
        excerpt TEXT,
        method TEXT,
        state TEXT,
        conflict INTEGER NOT NULL DEFAULT 0,
        conflict_note TEXT,
        PRIMARY KEY (opportunity_id, field)
    );

    CREATE TABLE change_log (
        id INTEGER PRIMARY KEY,
        opportunity_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        field TEXT,
        before TEXT,
        after TEXT,
        source_id TEXT,
        detected_at TEXT NOT NULL
    );
    CREATE INDEX idx_change_op ON change_log(opportunity_id, detected_at);

    CREATE TABLE runs (
        id INTEGER PRIMARY KEY,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        mode TEXT NOT NULL,
        sources TEXT,
        discovered INTEGER NOT NULL DEFAULT 0,
        inserted INTEGER NOT NULL DEFAULT 0,
        updated INTEGER NOT NULL DEFAULT 0,
        unchanged INTEGER NOT NULL DEFAULT 0,
        rejected INTEGER NOT NULL DEFAULT 0,
        requests INTEGER NOT NULL DEFAULT 0,
        bytes_read INTEGER NOT NULL DEFAULT 0,
        egress_mode TEXT,
        status TEXT,
        notes TEXT
    );

    CREATE TABLE quarantine (
        opportunity_id TEXT PRIMARY KEY,
        reason TEXT NOT NULL,
        detail TEXT,
        source_id TEXT,
        previous_publishable INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    """
}

TRACKED_DIFF_FIELDS = (
    "title",
    "eligibility",
    "registration_deadline",
    "submission_deadline",
    "published_at",
    "entry_fee",
    "prize",
    "status",
    "copyright_terms",
)

CHANGE_KINDS = {
    "registration_deadline": "registration_deadline_changed",
    "submission_deadline": "submission_deadline_changed",
    "prize": "prize_changed",
    "entry_fee": "fee_changed",
    "status": "status_changed",
    "title": "content_updated",
    "copyright_terms": "content_updated",
    "published_at": "content_updated",
}


def _change_kind(field: str, before: Any, after: Any) -> str:
    """A deadline that moved earlier is not an extension; say which it was."""
    if field in ("registration_deadline", "submission_deadline"):
        stem = field.split("_", 1)[0]  # registration / submission
        if before is None or after is None:
            return f"{stem}_deadline_set" if after is not None else f"{stem}_deadline_cleared"
        moved_later = comparable(after) > comparable(before)
        return f"{stem}_deadline_{'extended' if moved_later else 'shortened'}"
    return CHANGE_KINDS.get(field, "content_updated")


def canonical_json(opp: Opportunity) -> str:
    """Stable serialization: sorted keys, no escaping of non-ASCII."""
    payload = opp.model_dump(mode="json", exclude_none=False)
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def pretty_json(opp: Opportunity) -> str:
    payload = opp.model_dump(mode="json", exclude_none=False)
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        ensure_dirs()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA busy_timeout = 4000")
        self.init_schema()

    # -- lifecycle ---------------------------------------------------------
    def init_schema(self) -> None:
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            self._conn.executescript(SCHEMA_VERSIONS[1])
            self._conn.execute("PRAGMA user_version = 1")
            self.set_meta("schema_version", str(SCHEMA_VERSION))
            self.set_meta("created_at", now_iso())
        elif version > 1:  # pragma: no cover - future migrations
            raise RuntimeError(f"database was written by a newer version (user_version={version})")
        self.set_meta("schema_version", str(SCHEMA_VERSION))

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """One atomic unit of work; a failure leaves the previous data intact."""
        if self._conn.in_transaction:
            # SQLite resolves repeated savepoint names from the innermost scope.
            self._conn.execute("SAVEPOINT nested_write")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK TO nested_write")
                raise
            finally:
                self._conn.execute("RELEASE nested_write")
            return
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    def set_meta(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    # -- sources -----------------------------------------------------------
    def upsert_source(self, record: dict[str, Any]) -> None:
        row = {
            "source_type": "unknown",
            "grade": "unknown",
            "adapter": None,
            "enabled": 0,
            "health": "unknown",
            "last_run_at": None,
            "last_error": None,
            "consecutive_failures": 0,
            "review_status": "pending",
            "updated_at": now_iso(),
        }
        row.update(record)
        self._conn.execute(
            """
            INSERT INTO sources(id, name, enabled, source_type, grade, adapter, health,
                            last_run_at, last_error, consecutive_failures, review_status,
                            updated_at)
            VALUES(:id, :name, :enabled, :source_type, :grade, :adapter, :health,
                   :last_run_at, :last_error, :consecutive_failures, :review_status, :updated_at)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, enabled=excluded.enabled, source_type=excluded.source_type,
                grade=excluded.grade, adapter=excluded.adapter, health=excluded.health,
                last_run_at=excluded.last_run_at, last_error=excluded.last_error,
                consecutive_failures=excluded.consecutive_failures,
                review_status=excluded.review_status, updated_at=excluded.updated_at
            """,
            row,
        )

    def document_errors(self) -> dict[str, str]:
        rows = self._conn.execute(
            "SELECT source_id,error FROM documents WHERE error IS NOT NULL ORDER BY fetched_at"
        )
        return {row["source_id"]: row["error"].split(":")[0] for row in rows}

    def source_rows(self) -> list[sqlite3.Row]:
        return list(self._conn.execute("SELECT * FROM sources ORDER BY id"))

    def source_row(self, source_id: str) -> sqlite3.Row | None:
        return self._conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()

    # -- documents (conditional GET state) ---------------------------------
    def document_state(self, url: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM documents WHERE url = ?", (url,)).fetchone()
        return dict(row) if row else None

    def record_document(self, **fields: Any) -> None:
        columns = (
            "url",
            "source_id",
            "status",
            "content_hash",
            "etag",
            "last_modified",
            "fetched_at",
            "media_type",
            "byte_size",
            "error",
            "local_path",
        )
        values = [fields.get(c) for c in columns]
        placeholders = ",".join("?" for _ in columns)
        updates = ",".join(f"{c}=excluded.{c}" for c in columns if c not in ("url", "source_id"))
        self._conn.execute(
            f"INSERT INTO documents({','.join(columns)}) VALUES({placeholders}) "
            f"ON CONFLICT(url) DO UPDATE SET {updates}",
            values,
        )

    def unchanged_document(self, url: str, content_hash: str) -> bool:
        row = self._conn.execute(
            "SELECT content_hash FROM documents WHERE url = ?", (url,)
        ).fetchone()
        return bool(row and row["content_hash"] == content_hash)

    # -- opportunities -----------------------------------------------------
    def is_publishable(self, opp_id: str) -> bool:
        return bool(
            self._conn.execute(
                "SELECT 1 FROM opportunities WHERE id=? AND publishable=1 "
                "AND NOT EXISTS (SELECT 1 FROM quarantine WHERE opportunity_id=?)",
                (opp_id, opp_id),
            ).fetchone()
        )

    def get_opportunity(self, opp_id: str) -> Opportunity | None:
        row = self._conn.execute(
            "SELECT canonical_json FROM opportunities WHERE id = ?", (opp_id,)
        ).fetchone()
        return Opportunity.model_validate_json(row["canonical_json"]) if row else None

    def iter_opportunities(self, *, publishable_only: bool = False) -> Iterator[Opportunity]:
        sql = "SELECT canonical_json FROM opportunities"
        if publishable_only:
            sql += " WHERE publishable = 1"
        sql += " ORDER BY id"
        for row in self._conn.execute(sql):
            yield Opportunity.model_validate_json(row["canonical_json"])

    def iter_canonical(self) -> Iterator[tuple[str, str]]:
        """Stored ids with their raw payload, for revalidation that reports per-record failures."""
        for row in self._conn.execute("SELECT id, canonical_json FROM opportunities ORDER BY id"):
            yield row["id"], row["canonical_json"]

    def count(self, *, publishable_only: bool = False) -> int:
        sql = "SELECT COUNT(*) AS n FROM opportunities"
        if publishable_only:
            sql += " WHERE publishable = 1"
        return self._conn.execute(sql).fetchone()["n"]

    def upsert_opportunity(
        self,
        opp: Opportunity,
        *,
        publishable: bool,
        source_id: str,
        content_hash: str | None = None,
        log_discovery: bool = True,
    ) -> str:
        """Store a record and log what changed. Returns new / updated / unchanged."""
        stamp = now_iso()
        incoming = canonical_json(opp)
        existing = self.get_opportunity(opp.id)

        if existing is None:
            kind = "new"
            changes: list[tuple[str, Any, Any]] = []
        else:
            changes = [
                (f, getattr(existing, f), getattr(opp, f))
                for f in TRACKED_DIFF_FIELDS
                if _as_scalar(getattr(existing, f)) != _as_scalar(getattr(opp, f))
            ]
            kind = "updated" if changes else "unchanged"
            if not changes:
                opp.updated_at = existing.updated_at
                incoming = canonical_json(opp)

        deadline, deadline_kind = effective_deadline(opp)
        values = {
            "id": opp.id,
            "canonical_json": json.dumps(json.loads(incoming), ensure_ascii=False, sort_keys=True),
            "schema_version": opp.schema_version,
            "title": opp.title,
            "title_norm": opp.title_norm,
            "categories": ",".join(opp.categories),
            "primary_source": opp.source.source_id,
            "canonical_url": opp.source.canonical_url,
            "status": opp.status,
            "grade": opp.verification.source_grade,
            "publishable": 1 if publishable else 0,
            "deadline": _iso(deadline),
            "deadline_kind": deadline_kind,
            "published_on": _iso(opp.published_at),
            "content_hash": content_hash or opp.source.content_hash,
            "first_seen_at": (
                existing.created_at.isoformat() if existing and existing.created_at else stamp
            ),
            "last_seen_at": stamp,
            "updated_at": stamp,
        }
        columns = ",".join(values)
        placeholders = ",".join("?" for _ in values)
        updates = ",".join(f"{c}=excluded.{c}" for c in values if c not in ("id", "first_seen_at"))
        self._conn.execute(
            f"INSERT INTO opportunities({columns}) VALUES({placeholders}) "
            f"ON CONFLICT(id) DO UPDATE SET {updates}",
            list(values.values()),
        )

        for field, before, after in changes:
            self._conn.execute(
                "INSERT INTO change_log(opportunity_id, kind, field, before, after, "
                "source_id, detected_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (
                    opp.id,
                    _change_kind(field, before, after),
                    field,
                    _iso(before),
                    _iso(after),
                    source_id,
                    stamp,
                ),
            )
        if kind == "new" and log_discovery:
            self._conn.execute(
                "INSERT INTO change_log(opportunity_id, kind, field, before, after, "
                "source_id, detected_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (opp.id, "discovered", None, None, None, source_id, stamp),
            )
        return kind

    def link_source(self, opp: Opportunity) -> None:
        for ref in [opp.source, *opp.alternates]:
            self._conn.execute(
                "INSERT INTO opportunity_sources(opportunity_id, source_id, canonical_url, "
                "application_url, "
                "first_seen_at, last_seen_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(opportunity_id, canonical_url) DO UPDATE SET "
                "application_url=COALESCE(excluded.application_url, application_url), "
                "last_seen_at=excluded.last_seen_at",
                (
                    opp.id,
                    ref.source_id,
                    ref.canonical_url,
                    ref.application_url,
                    _iso(ref.first_seen_at),
                    _iso(ref.last_seen_at),
                ),
            )

    def store_evidence(self, opp: Opportunity) -> None:
        for field, ev in opp.verification.field_evidence.items():
            self._conn.execute(
                "INSERT INTO evidence(opportunity_id, field, source_url, observed_at, excerpt, "
                "method, state, "
                "conflict, conflict_note) VALUES(?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(opportunity_id, field) DO UPDATE SET source_url=excluded.source_url, "
                "observed_at=excluded.observed_at, excerpt=excluded.excerpt, "
                "method=excluded.method, "
                "state=excluded.state, conflict=excluded.conflict, "
                "conflict_note=excluded.conflict_note",
                (
                    opp.id,
                    field,
                    ev.source_url,
                    _iso(ev.observed_at),
                    ev.excerpt,
                    ev.method,
                    ev.state,
                    1 if ev.conflict else 0,
                    ev.conflict_note,
                ),
            )

    # -- quarantine --------------------------------------------------------
    def quarantine(
        self, opp_id: str, reason: str, detail: str = "", source_id: str | None = None
    ) -> None:
        row = self._conn.execute(
            "SELECT publishable FROM opportunities WHERE id = ?", (opp_id,)
        ).fetchone()
        was = int(row["publishable"]) if row else 0
        self._conn.execute(
            "INSERT INTO quarantine(opportunity_id, reason, detail, source_id, "
            "previous_publishable, created_at) "
            "VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(opportunity_id) DO UPDATE SET reason=excluded.reason, "
            "detail=excluded.detail, "
            "previous_publishable=excluded.previous_publishable, "
            "created_at=excluded.created_at",
            (opp_id, reason, detail[:500], source_id, was, now_iso()),
        )
        self._conn.execute("UPDATE opportunities SET publishable = 0 WHERE id = ?", (opp_id,))

    def release_quarantine(self, opp_id: str) -> None:
        """Unhide the record, restoring the visibility it had before quarantine."""
        row = self._conn.execute(
            "SELECT previous_publishable FROM quarantine WHERE opportunity_id = ?", (opp_id,)
        ).fetchone()
        self._conn.execute("DELETE FROM quarantine WHERE opportunity_id = ?", (opp_id,))
        if row is not None:
            self._conn.execute(
                "UPDATE opportunities SET publishable = ? WHERE id = ?",
                (int(row["previous_publishable"]), opp_id),
            )

    def quarantined(self) -> list[sqlite3.Row]:
        return list(
            self._conn.execute("SELECT * FROM quarantine ORDER BY created_at DESC, opportunity_id")
        )

    # -- runs --------------------------------------------------------------
    def start_run(self, mode: str, sources: list[str]) -> int:
        cur = self._conn.execute(
            "INSERT INTO runs(started_at, mode, sources, status) VALUES(?,?,?,?)",
            (now_iso(), mode, ",".join(sources), "running"),
        )
        return int(cur.lastrowid or 0)

    def finish_run(self, run_id: int, **stats: Any) -> None:
        allowed = {
            "discovered",
            "inserted",
            "updated",
            "unchanged",
            "rejected",
            "requests",
            "bytes_read",
            "egress_mode",
            "status",
            "notes",
        }
        payload = {k: v for k, v in stats.items() if k in allowed}
        payload["finished_at"] = now_iso()
        sets = ",".join(f"{k}=?" for k in payload)
        # `sets` is built from keys already filtered against a fixed allow-list.
        self._conn.execute(
            f"UPDATE runs SET {sets} WHERE id = ?",  # noqa: S608
            [*payload.values(), run_id],
        )

    def last_run(self) -> sqlite3.Row | None:
        return self._conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()

    def run_history(self, limit: int = 10) -> list[sqlite3.Row]:
        return list(self._conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)))

    def recent_changes(self, limit: int = 50) -> list[sqlite3.Row]:
        return list(
            self._conn.execute("SELECT * FROM change_log ORDER BY id DESC LIMIT ?", (limit,))
        )


def effective_deadline(opp: Opportunity) -> tuple[Any, str | None]:
    """The deadline that drives sorting: submission first, else registration."""
    if opp.submission_deadline is not None:
        return opp.submission_deadline, "submission"
    if opp.registration_deadline is not None:
        return opp.registration_deadline, "registration"
    return None, None


def _iso(value: Any) -> str | None:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return None if value is None else str(value)


def _as_scalar(value: Any) -> Any:
    """Compare two field values without tripping over models, dates and dict order."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if hasattr(value, "model_dump"):
        return json.dumps(value.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False, default=_iso)
    return value


__all__ = [
    "CHANGE_KINDS",
    "TRACKED_DIFF_FIELDS",
    "Database",
    "canonical_json",
    "effective_deadline",
    "now_iso",
    "pretty_json",
]
