"""Append-only observations and independent decisions. No automatic promotion."""

import hashlib
import re
import sqlite3
import unicodedata
from datetime import UTC, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from crawler.models.opportunity import Opportunity
from crawler.security.urls import validate_public_url

Dimension = Literal[
    "degree",
    "discipline",
    "enrolment",
    "study_duration",
    "age",
    "nationality",
    "residence",
    "language",
    "location",
    "cycle",
    "prior_participation",
]


class Rule(BaseModel):
    """An unknown clause cannot be dropped from an AND, OR or EXCEPT expression."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    op: Literal["term", "all", "any", "except"] = "term"
    dimension: Dimension | None = None
    meaning: Literal["unknown", "unstated", "unrestricted", "restricted"] = "unknown"
    value: str = Field(default="", max_length=600)
    evidence: str = Field(default="", max_length=280)
    children: tuple["Rule", ...] = ()

    @model_validator(mode="after")
    def consistent(self):
        if self.op == "term":
            if not self.dimension or self.children:
                raise ValueError("Expected one dimension")
            if bool(self.value.strip()) != (self.meaning == "restricted"):
                raise ValueError("A restriction must name its value")
            if self.meaning in {"unrestricted", "restricted"} and not self.evidence.strip():
                raise ValueError("Explicit claim needs evidence")
        elif (
            self.dimension
            or self.value
            or self.evidence
            or self.meaning != "unknown"
            or len(self.children) < 2
            or (self.op == "except" and len(self.children) != 2)
        ):
            raise ValueError("Invalid logical expression")
        return self

    def semantic(self):
        if self.op == "term":
            return (self.op, self.dimension, self.meaning, normalize(self.value))
        parts = [child.semantic() for child in self.children]
        return self.op, tuple(parts if self.op == "except" else sorted(parts))

    def terms(self):
        if self.op == "term":
            yield self
        for child in self.children:
            yield from child.terms()


def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().casefold().rstrip(".")


class Fact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    item: str = Field(min_length=1)
    field: Literal[
        "eligibility",
        "registration_deadline",
        "submission_deadline",
        "registration_opens_at",
        "status",
        "title",
    ]
    value: str = Field(max_length=1000)
    rule: Rule | None = None
    url: str
    locator: str
    excerpt: str = Field(max_length=280)
    digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    adapter: str = Field(min_length=1)
    fetched: AwareDatetime | None
    verified: AwareDatetime | None
    valid_from: AwareDatetime | None = None
    valid_to: AwareDatetime | None = None
    expires: AwareDatetime | None = None
    source_state: Literal["ok", "missing", "conflict", "error"] = "ok"

    @model_validator(mode="after")
    def validate_fact(self):
        validate_public_url(self.url, require_https=True)
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("Empty interval")
        if self.fetched and self.verified and self.verified < self.fetched:
            raise ValueError("Verification precedes acquisition")
        if self.rule and self.field != "eligibility":
            raise ValueError("Unexpected rule")
        return self

    def issues(self, at):
        issues = set()
        if self.source_state != "ok":
            issues.add("conflict" if self.source_state == "conflict" else "source_anomaly")
        if not all(
            (
                self.excerpt.strip(),
                self.digest,
                self.locator.strip(),
                self.verified,
                self.fetched,
                self.value.strip(),
                self.expires,
            )
        ):
            issues.add("incomplete")
        if self.expires and self.expires <= at:
            issues.add("expired")
        if self.verified and self.verified > at:
            issues.add("future")
        return issues


def diff(old, new, at):
    changed = new.issues(at)
    if not old:
        return changed | {"new"}
    if (old.item, old.field) != (new.item, new.field):
        raise ValueError("Different fact identities")
    if (old.url, old.locator) != (new.url, new.locator):
        changed.add("evidence_moved")
    if old.excerpt != new.excerpt or old.digest != new.digest:
        changed.add("evidence_changed")
    if (old.valid_from, old.valid_to) != (new.valid_from, new.valid_to):
        changed.add("validity_changed")
    if (old.rule and not new.rule) or (old.value and not new.value):
        changed.add("parser_regression")
    if old.rule and new.rule:
        before, after = (
            {t.semantic() for t in r.terms() if t.meaning == "restricted"}
            for r in (old.rule, new.rule)
        )
        if before - after:
            changed.add("removed")
        if after - before:
            changed.add("added")
        if old.rule.semantic() != new.rule.semantic():
            changed.add("logic_changed")
    elif new.rule:
        changed.add("structured")
    if old.value != new.value:
        if normalize(old.value) == normalize(new.value):
            changed.add("wording")
        else:
            changed.add(
                {
                    "status": "status_changed",
                    "eligibility": "eligibility_changed",
                    "title": "title_changed",
                }.get(old.field, "date_changed")
            )
    if old.url != new.url and (
        normalize(old.value) != normalize(new.value) or "logic_changed" in changed
    ):
        changed.add("conflict")
    return changed


def stamp(value):
    if value.tzinfo is None:
        raise ValueError("Timezone required")
    return value.astimezone(UTC).isoformat(timespec="microseconds")


class Ledger:
    """System time is assigned on insertion. A decision is a new event even on rollback."""

    def __init__(self, path, *, clock=lambda: datetime.now(UTC)):
        self.db = sqlite3.connect(path, isolation_level="IMMEDIATE")
        self.clock = clock
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS observations(
          id INTEGER PRIMARY KEY, item TEXT, field TEXT, known TEXT, body TEXT,
          fingerprint TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS decisions(
          seq INTEGER PRIMARY KEY, observation INTEGER REFERENCES observations(id),
          known TEXT, action TEXT CHECK(action IN ('confirm','reject','isolate','rollback')),
          reviewer TEXT NOT NULL, basis TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_fact ON observations(item, field, known);
        """)

    def _observe(self, fact):
        body = fact.model_dump_json()
        key = hashlib.sha256(body.encode()).hexdigest()
        self.db.execute(
            "INSERT OR IGNORE INTO observations(item,field,known,body,fingerprint) "
            "VALUES(?,?,?,?,?)",
            (fact.item, fact.field, stamp(self.clock()), body, key),
        )
        return self.db.execute(
            "SELECT id FROM observations WHERE fingerprint=?", (key,)
        ).fetchone()[0]

    def observe(self, fact):
        with self.db:
            return self._observe(fact)

    def import_review(self, facts, *, reviewer, basis):
        """Load a reviewed file separately. Never supersede subsequent decisions on replay."""
        if not reviewer.strip() or not basis.strip() or not facts:
            raise ValueError("Missing adjudication")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            for fact in facts:
                if fact.issues(now) or (fact.valid_to and now >= fact.valid_to):
                    raise ValueError("Unusable independent evidence")
                oid = self._observe(fact)
                self.db.execute(
                    """INSERT INTO decisions(observation,known,action,reviewer,basis)
                    SELECT ?,?,'confirm',?,? WHERE NOT EXISTS
                    (SELECT 1 FROM decisions WHERE observation=?)""",
                    (oid, stamp(self.clock()), reviewer, basis, oid),
                )

    def migrate(self, payload):
        """v1 has no independent adjudications or expiry. Import to pending only, atomically."""
        if payload["schema_version"] != 1:
            raise ValueError("Unknown schema")
        ids = set()
        with self.db:
            for raw in payload["items"]:
                item = Opportunity.model_validate(raw)
                if item.id in ids:
                    raise ValueError("Duplicate")
                ids.add(item.id)
                for field in (
                    "title",
                    "eligibility",
                    "registration_deadline",
                    "submission_deadline",
                    "registration_opens_at",
                    "status",
                ):
                    value = (
                        item.eligibility.note if field == "eligibility" else getattr(item, field)
                    )
                    value = payload.get("coarse_dates", {}).get(item.id, {}).get(field) or value
                    if not value:
                        continue
                    e = item.verification.field_evidence.get(field)
                    self._observe(
                        Fact(
                            item=item.id,
                            field=field,
                            value=str(value),
                            url=e.source_url if e else item.source.canonical_url,
                            locator="field_evidence." + field if e else "",
                            excerpt=e.excerpt or "" if e else "",
                            digest=item.source.content_hash,
                            adapter=payload["software_version"],
                            fetched=None,
                            verified=item.source.last_verified_at,
                            source_state="conflict"
                            if e and e.conflict
                            else "missing"
                            if not e
                            else "ok",
                        )
                    )

    def decide(self, oid, action, *, reviewer, basis):
        if not reviewer.strip() or not basis.strip():
            raise ValueError("Reviewer and independent evidence required")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT body,known FROM observations WHERE id=?", (oid,)
            ).fetchone()
            now = self.clock()
            if not row or row[1] > stamp(now):
                raise ValueError("Unknown observation")
            fact = Fact.model_validate_json(row[0])
            if action in {"confirm", "rollback"} and fact.issues(now):
                raise ValueError("Evidence unresolved")
            if (
                action == "rollback"
                and not self.db.execute(
                    "SELECT 1 FROM decisions WHERE observation=? AND action='confirm'", (oid,)
                ).fetchone()
            ):
                raise ValueError("Rollback requires previous confirmation")
            self.db.execute(
                "INSERT INTO decisions(observation,known,action,reviewer,basis) VALUES(?,?,?,?,?)",
                (oid, stamp(now), action, reviewer, basis),
            )

    def resolve(self, item, field, *, valid, known):
        """Return the last applicable decision and its issues. Expiry never revives older data."""
        rows = self.db.execute(
            """
            SELECT o.id,o.body,d.action FROM observations o JOIN decisions d ON o.id=d.observation
            WHERE o.item=? AND o.field=? AND o.known<=? AND d.known<=?
            ORDER BY d.known DESC,d.seq DESC""",
            (item, field, stamp(known), stamp(known)),
        )
        seen = set()
        for oid, body, action in rows:
            if oid in seen:
                continue
            seen.add(oid)
            fact = Fact.model_validate_json(body)
            if action not in {"confirm", "rollback"}:
                continue
            if valid < (fact.valid_from or fact.fetched):
                continue
            if fact.valid_to and valid >= fact.valid_to:
                continue
            return fact, fact.issues(known)
        return None, {"unknown"}
