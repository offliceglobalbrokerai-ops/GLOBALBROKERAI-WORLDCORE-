"""Temporal legal register and provenance-aware provision graph.

Dates are explicit source facts, never inferred. Intervals use inclusive start and
exclusive end: [valid_from, valid_to). A missing end means no known end date.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date
from typing import Any


ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS legal_act (
    act_id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    official_identifier TEXT NOT NULL,
    title TEXT NOT NULL,
    act_type TEXT NOT NULL,
    source_uri TEXT NOT NULL,
    source_authority TEXT,
    publication_date TEXT,
    record_status TEXT NOT NULL,
    source_payload_json TEXT NOT NULL,
    source_payload_sha256 TEXT NOT NULL,
    UNIQUE(jurisdiction, official_identifier)
);
CREATE TABLE IF NOT EXISTS provision (
    provision_id TEXT PRIMARY KEY,
    act_id TEXT NOT NULL REFERENCES legal_act(act_id),
    parent_provision_id TEXT REFERENCES provision(provision_id),
    provision_type TEXT NOT NULL,
    official_label TEXT NOT NULL,
    sequence INTEGER,
    UNIQUE(act_id, provision_id)
);
CREATE TABLE IF NOT EXISTS provision_version (
    version_id TEXT PRIMARY KEY,
    provision_id TEXT NOT NULL REFERENCES provision(provision_id),
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    text TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    source_uri TEXT NOT NULL,
    source_snapshot_sha256 TEXT,
    CHECK(valid_to IS NULL OR valid_to > valid_from),
    UNIQUE(provision_id, valid_from)
);
CREATE INDEX IF NOT EXISTS idx_provision_version_period
    ON provision_version(provision_id, valid_from, valid_to);
CREATE TABLE IF NOT EXISTS legal_relation (
    relation_id TEXT PRIMARY KEY,
    from_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    to_id TEXT NOT NULL,
    effective_from TEXT,
    effective_to TEXT,
    source_uri TEXT NOT NULL,
    evidence_text TEXT,
    source_payload_json TEXT NOT NULL,
    CHECK(effective_to IS NULL OR effective_from IS NULL OR effective_to > effective_from),
    UNIQUE(from_id, relation_type, to_id, effective_from)
);
CREATE INDEX IF NOT EXISTS idx_legal_relation_from ON legal_relation(from_id, relation_type);
CREATE INDEX IF NOT EXISTS idx_legal_relation_to ON legal_relation(to_id, relation_type);
"""


def _date(value: str | None, field: str, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise ValueError(f"{field} is required")
        return None
    if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
        raise ValueError(f"{field} must use YYYY-MM-DD")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} is not a real calendar date") from exc
    return value


def connect(database: str = ":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(database)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    return db


@contextmanager
def _atomic_write(db: sqlite3.Connection):
    """Make one operation atomic without committing a caller's outer transaction."""
    db.execute("SAVEPOINT legal_temporal_write")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK TO SAVEPOINT legal_temporal_write")
        db.execute("RELEASE SAVEPOINT legal_temporal_write")
        raise
    else:
        db.execute("RELEASE SAVEPOINT legal_temporal_write")


def register_act(
    db: sqlite3.Connection,
    *,
    act_id: str,
    jurisdiction: str,
    official_identifier: str,
    title: str,
    act_type: str,
    source_uri: str,
    record_status: str,
    source_payload: dict[str, Any],
    source_authority: str | None = None,
    publication_date: str | None = None,
) -> None:
    required = (act_id, jurisdiction, official_identifier, title, act_type, source_uri, record_status)
    if any(not isinstance(item, str) or not item.strip() for item in required):
        raise ValueError("All required legal-act fields must be non-empty strings")
    _date(publication_date, "publication_date")
    payload = json.dumps(source_payload, ensure_ascii=False, sort_keys=True)
    import hashlib
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    with _atomic_write(db):
        db.execute(
            """INSERT INTO legal_act
            (act_id, jurisdiction, official_identifier, title, act_type, source_uri,
             source_authority, publication_date, record_status, source_payload_json,
             source_payload_sha256)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(act_id) DO UPDATE SET
              title=excluded.title, act_type=excluded.act_type, source_uri=excluded.source_uri,
              source_authority=excluded.source_authority, publication_date=excluded.publication_date,
              record_status=excluded.record_status, source_payload_json=excluded.source_payload_json,
              source_payload_sha256=excluded.source_payload_sha256""",
            (act_id, jurisdiction, official_identifier, title, act_type, source_uri,
             source_authority, publication_date, record_status, payload, digest),
        )


def add_provision(
    db: sqlite3.Connection,
    *,
    provision_id: str,
    act_id: str,
    provision_type: str,
    official_label: str,
    text: str,
    valid_from: str,
    source_uri: str,
    valid_to: str | None = None,
    parent_provision_id: str | None = None,
    sequence: int | None = None,
    source_snapshot_sha256: str | None = None,
) -> None:
    start = _date(valid_from, "valid_from", required=True)
    end = _date(valid_to, "valid_to")
    if end is not None and end <= start:
        raise ValueError("valid_to must be later than valid_from")
    if not all(isinstance(v, str) and v.strip() for v in
               (provision_id, act_id, provision_type, official_label, text, source_uri)):
        raise ValueError("Provision identifiers, labels, text and source_uri are required")
    import hashlib
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()

    with _atomic_write(db):
        existing = db.execute(
            "SELECT act_id FROM provision WHERE provision_id=?", (provision_id,)
        ).fetchone()
        if existing is None:
            db.execute(
                """INSERT INTO provision
                (provision_id, act_id, parent_provision_id, provision_type, official_label, sequence)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (provision_id, act_id, parent_provision_id, provision_type, official_label, sequence),
            )
        elif existing["act_id"] != act_id:
            raise ValueError("A provision_id cannot be reassigned to another legal act")

        overlaps = db.execute(
            """SELECT version_id FROM provision_version
            WHERE provision_id=? AND NOT (
              (valid_to IS NOT NULL AND valid_to <= ?)
              OR (? IS NOT NULL AND valid_from >= ?)
            )""",
            (provision_id, start, end, end),
        ).fetchall()
        if overlaps:
            raise ValueError("Provision version overlaps an existing validity interval")

        version_id = f"{provision_id}@{start}"
        db.execute(
            """INSERT INTO provision_version
            (version_id, provision_id, valid_from, valid_to, text, content_sha256,
             source_uri, source_snapshot_sha256)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (version_id, provision_id, start, end, text, digest, source_uri,
             source_snapshot_sha256),
        )
        db.commit()


def add_relation(
    db: sqlite3.Connection,
    *,
    relation_id: str,
    from_id: str,
    relation_type: str,
    to_id: str,
    source_uri: str,
    effective_from: str | None = None,
    effective_to: str | None = None,
    evidence_text: str | None = None,
    source_payload: dict[str, Any] | None = None,
) -> None:
    start = _date(effective_from, "effective_from")
    end = _date(effective_to, "effective_to")
    if start and end and end <= start:
        raise ValueError("effective_to must be later than effective_from")
    if not all(isinstance(v, str) and v.strip() for v in
               (relation_id, from_id, relation_type, to_id, source_uri)):
        raise ValueError("Relation identifiers, type and source_uri are required")
    payload = json.dumps(source_payload or {}, ensure_ascii=False, sort_keys=True)
    with _atomic_write(db):
        db.execute(
            """INSERT INTO legal_relation
            (relation_id, from_id, relation_type, to_id, effective_from, effective_to,
             source_uri, evidence_text, source_payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (relation_id, from_id, relation_type, to_id, start, end, source_uri,
             evidence_text, payload),
        )


def provision_as_of(
    db: sqlite3.Connection, provision_id: str, on_date: str
) -> sqlite3.Row | None:
    day = _date(on_date, "on_date", required=True)
    return db.execute(
        """SELECT p.provision_id, p.act_id, p.provision_type, p.official_label,
                  v.valid_from, v.valid_to, v.text, v.content_sha256, v.source_uri,
                  v.source_snapshot_sha256
           FROM provision p JOIN provision_version v USING(provision_id)
           WHERE p.provision_id=? AND v.valid_from <= ?
             AND (v.valid_to IS NULL OR ? < v.valid_to)
           ORDER BY v.valid_from DESC LIMIT 1""",
        (provision_id, day, day),
    ).fetchone()


def relations_from(
    db: sqlite3.Connection, entity_id: str, relation_type: str | None = None
) -> list[sqlite3.Row]:
    if relation_type is None:
        rows = db.execute(
            "SELECT * FROM legal_relation WHERE from_id=? ORDER BY relation_type, to_id",
            (entity_id,),
        )
    else:
        rows = db.execute(
            """SELECT * FROM legal_relation WHERE from_id=? AND relation_type=?
               ORDER BY to_id""",
            (entity_id, relation_type),
        )
    return list(rows)
