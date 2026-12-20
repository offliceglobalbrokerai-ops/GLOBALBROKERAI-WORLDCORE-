# Historical Bulk Import — 500,000 Record Capacity

## Purpose
Provide a bounded, streaming import path for up to 500,000 historical metadata
records per input file. This is an ingestion capability, not a claim that the
historical corpus already exists or that 500,000 records have been collected.

## Input format
UTF-8 JSON Lines (JSONL), one JSON object per line. Each record must satisfy the
existing `MetaParallelBatchEngine` schema:
- `record_id`: stable unique identifier;
- `jurisdiction_id`: historical jurisdiction scope;
- `module_id`: destination module;
- `schema_version`: record schema version;
- `source_ref`: source catalogue or archival reference;
- `payload`: JSON object containing the historical record.

## Processing
- Stream records from disk; do not load the complete file into memory.
- Enforce a hard configurable cap no higher than 500,000 records per import.
- Parse each line and report malformed JSON with its line number.
- Reuse the idempotent SQLite batch engine, record hashes and checkpoints.
- Preserve duplicate detection and reject conflicting reuse of an identifier.
- Return counts for received, committed, duplicate and rejected records.

## Data quality gates
A successful technical import does not mean that historical claims are true.
Each payload must retain source references, archival identifiers where available,
date precision, jurisdiction, evidence status, rights status and provenance.
Unverified claims must remain explicitly unverified. Missing sources, unknown
dates and conflicting interpretations must not be silently filled in.

## GitHub storage policy
Do not commit a large historical database or bulk JSONL corpus into the source
repository. Keep application code, schemas, tests and small synthetic fixtures
in GitHub. Store actual datasets in a separately managed database/object store
with backups, access controls, retention rules and licensing metadata. Git LFS
is not a substitute for a queryable database.

## Current status
The importer code and five tests have been added. Tests are authored but not
executed. No 500,000 historical records have been loaded. The current capability
is a maximum input capacity of 500,000 records per JSONL import, subject to
runtime, disk, validation and source availability.
