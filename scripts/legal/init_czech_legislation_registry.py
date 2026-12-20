#!/usr/bin/env python3
"""Create an empty, versioned schema for Czech legislation and its temporal history.

This initializes structure only. It downloads, imports and asserts no legal texts.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = "1.0.0"

DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS legal_sources (
    source_id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN
        ('official_gazette','official_portal','court_database','publisher','other')),
    source_url TEXT,
    publisher TEXT,
    retrieval_method TEXT,
    retrieved_at_utc TEXT,
    source_license TEXT,
    reuse_terms_url TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','checked','verified','rejected')),
    source_sha256 TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS legal_acts (
    act_id TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL DEFAULT 'CZ',
    act_type TEXT NOT NULL,
    act_number TEXT NOT NULL,
    act_year INTEGER NOT NULL CHECK(act_year BETWEEN 1 AND 9999),
    short_title TEXT,
    official_title TEXT,
    promulgation_date TEXT,
    publication_collection TEXT,
    publication_part TEXT,
    source_id TEXT REFERENCES legal_sources(source_id),
    canonical_uri TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','partially_verified','verified','rejected')),
    created_at_utc TEXT NOT NULL,
    UNIQUE(jurisdiction, act_type, act_number, act_year)
);

CREATE TABLE IF NOT EXISTS legal_act_events (
    event_id TEXT PRIMARY KEY,
    act_id TEXT NOT NULL REFERENCES legal_acts(act_id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK(event_type IN
        ('promulgated','effective','amended','repealed','annulled','suspended',
         'reinstated','consolidated','corrected','other')),
    event_date TEXT,
    effective_from TEXT,
    effective_to TEXT,
    related_act_id TEXT REFERENCES legal_acts(act_id),
    source_id TEXT REFERENCES legal_sources(source_id),
    source_locator TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','partially_verified','verified','rejected')),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS legal_provisions (
    provision_id TEXT PRIMARY KEY,
    act_id TEXT NOT NULL REFERENCES legal_acts(act_id) ON DELETE CASCADE,
    parent_provision_id TEXT REFERENCES legal_provisions(provision_id),
    provision_type TEXT NOT NULL CHECK(provision_type IN
        ('part','title','chapter','section','article','paragraph','subparagraph',
         'point','annex','other')),
    provision_label TEXT NOT NULL,
    sort_key TEXT,
    UNIQUE(act_id, parent_provision_id, provision_type, provision_label)
);

CREATE TABLE IF NOT EXISTS legal_provision_versions (
    version_id TEXT PRIMARY KEY,
    provision_id TEXT NOT NULL REFERENCES legal_provisions(provision_id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL CHECK(version_number > 0),
    text_content TEXT,
    valid_from TEXT,
    valid_to TEXT,
    publication_date TEXT,
    amendment_act_id TEXT REFERENCES legal_acts(act_id),
    source_id TEXT REFERENCES legal_sources(source_id),
    source_locator TEXT,
    source_sha256 TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','partially_verified','verified','rejected')),
    is_current_snapshot INTEGER NOT NULL DEFAULT 0 CHECK(is_current_snapshot IN (0,1)),
    UNIQUE(provision_id, version_number),
    CHECK(valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from)
);

CREATE TABLE IF NOT EXISTS legal_amendment_links (
    link_id TEXT PRIMARY KEY,
    amending_act_id TEXT NOT NULL REFERENCES legal_acts(act_id),
    amended_act_id TEXT NOT NULL REFERENCES legal_acts(act_id),
    amendment_kind TEXT NOT NULL,
    provision_reference TEXT,
    effective_from TEXT,
    source_id TEXT REFERENCES legal_sources(source_id),
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK(verification_status IN ('unverified','partially_verified','verified','rejected')),
    notes TEXT,
    UNIQUE(amending_act_id, amended_act_id, amendment_kind, provision_reference)
);

CREATE TABLE IF NOT EXISTS decision_legal_references (
    reference_id TEXT PRIMARY KEY,
    decision_record_id TEXT NOT NULL,
    decision_partition TEXT NOT NULL CHECK(decision_partition IN
        ('justice','czcdc','unclassified')),
    act_id TEXT REFERENCES legal_acts(act_id),
    provision_id TEXT REFERENCES legal_provisions(provision_id),
    cited_label_raw TEXT NOT NULL,
    cited_text_raw TEXT,
    reference_role TEXT NOT NULL DEFAULT 'unknown'
        CHECK(reference_role IN ('applied','interpreted','mentioned','distinguished',
                                 'overruled','unknown')),
    reference_date_context TEXT,
    resolved_status TEXT NOT NULL DEFAULT 'unresolved'
        CHECK(resolved_status IN ('unresolved','candidate','verified','rejected')),
    resolution_method TEXT,
    source_locator TEXT,
    UNIQUE(decision_record_id, decision_partition, cited_label_raw, reference_role)
);

CREATE TABLE IF NOT EXISTS legal_ingestion_runs (
    run_id TEXT PRIMARY KEY,
    source_id TEXT REFERENCES legal_sources(source_id),
    started_at_utc TEXT NOT NULL,
    completed_at_utc TEXT,
    input_uri TEXT,
    input_sha256 TEXT,
    records_seen INTEGER NOT NULL DEFAULT 0,
    records_created INTEGER NOT NULL DEFAULT 0,
    records_updated INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'started'
        CHECK(status IN ('started','completed','failed','partial')),
    report_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_legal_acts_number_year
    ON legal_acts(act_number, act_year);
CREATE INDEX IF NOT EXISTS idx_legal_acts_promulgation
    ON legal_acts(promulgation_date);
CREATE INDEX IF NOT EXISTS idx_legal_events_effective
    ON legal_act_events(effective_from, effective_to);
CREATE INDEX IF NOT EXISTS idx_provisions_act_label
    ON legal_provisions(act_id, provision_label);
CREATE INDEX IF NOT EXISTS idx_provision_versions_dates
    ON legal_provision_versions(provision_id, valid_from, valid_to);
CREATE INDEX IF NOT EXISTS idx_amendments_effective
    ON legal_amendment_links(amended_act_id, effective_from);
CREATE INDEX IF NOT EXISTS idx_decision_refs_resolution
    ON decision_legal_references(resolved_status, act_id, provision_id);
"""

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=(
        Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/"
        "cz-court-decisions/judikatura-staging.sqlite3"
    ))
    args = parser.parse_args()
    db = args.db.expanduser().resolve()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    try:
        conn.executescript(DDL)
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS import_metadata "
            "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS worldcore_schema_migrations "
            "(version TEXT PRIMARY KEY, applied_at_utc TEXT NOT NULL, description TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT OR IGNORE INTO worldcore_schema_migrations "
            "(version, applied_at_utc, description) VALUES(?,?,?)",
            (SCHEMA_VERSION, now, "Czech legislation registry and temporal provision schema"),
        )
        conn.execute(
            "INSERT OR REPLACE INTO import_metadata(key,value) VALUES(?,?)",
            ("czech_legislation_registry_schema", SCHEMA_VERSION),
        )
        conn.commit()
        counts = {}
        for table in (
            "legal_sources", "legal_acts", "legal_act_events", "legal_provisions",
            "legal_provision_versions", "legal_amendment_links",
            "decision_legal_references", "legal_ingestion_runs",
        ):
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(json.dumps({
            "database": str(db),
            "schema_version": SCHEMA_VERSION,
            "initialized_at_utc": now,
            "tables": counts,
            "legal_data_imported": False,
            "note": "Empty schema only; no legislation or historical wording was downloaded.",
        }, ensure_ascii=False, indent=2))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
