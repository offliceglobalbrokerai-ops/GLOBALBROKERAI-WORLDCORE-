# Czech Legal Bulk Import X

## Purpose

A Czech-only, streaming intake pipeline for caller-supplied legal metadata. It
processes bounded chunks, validates the record contract, requires explicit source
and archive verification callbacks, and commits accepted metadata through
`MetaParallelBatchEngine`. The batch engine's checkpoint interval should remain
1,000 unique committed records.

## Required record shape

Each input item contains:
- `record_id`: stable unique identifier;
- `source_ref`: official source reference;
- `payload.legal_document_type`;
- `payload.official_identifier`;
- `payload.title`;
- `payload.source_id`;
- `payload.published_on` and `payload.effective_from`;
- `payload.archive_id`;
- `payload.content_sha256`;
- `payload.rights_status = permitted`.

The loader sets `jurisdiction_id=CZ`, `module_id=CZ-LEGAL-CORPUS`, and
schema version `1.0.0`. It never accepts a caller's jurisdiction override.

## Fail-closed evidence gates

Two callbacks are mandatory for a record to reach the batch engine:
- source verifier: confirms the source record is reviewed/active and appropriate
  for the supplied jurisdiction and source reference;
- archive verifier: confirms the archive ID exists and its stored bytes match the
  supplied SHA-256 digest.

Without both callbacks, the record is rejected and quarantined. Rights must be
explicitly marked `permitted`; the flag itself is not a substitute for a recorded
rights decision in the underlying source/archive systems.

## Scale and checkpointing

The loader streams input in chunks (default 500, maximum 1,000) to bound memory.
The existing batch engine performs durable SQLite transactions and creates
checkpoints after every 1,000 unique committed records for each configured scope.
Replays are idempotent at the batch engine's record ID/hash boundary.

The 10,000-record test uses synthetic fixtures only. It demonstrates pipeline
capacity and checkpoint behavior; it is not an import of 10,000 real Czech laws.

## Limitations

- No network fetching or automatic e-Sbírka API calls.
- No automatic extraction of acts, sections, amendments, or judgments from PDFs.
- No legal interpretation, legal effect determination, or completeness certification.
- Source/archive verification depends on injected adapters and their evidence.
- The current test suite is authored but has not been run in this change.
