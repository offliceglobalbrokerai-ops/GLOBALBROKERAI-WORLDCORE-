# CZ Legal AI Continuous Validation X

## Purpose
A local-first, SQLite-backed, bounded-memory validation ledger for caller-supplied
Czech legal AI records. It accepts a batch of up to 500,000 records and records
per-item validation outcomes and a deterministic SHA-256 batch digest.

## Contract
Required envelope fields: record_id, record_type, jurisdiction_id, source_ref,
payload, created_at. Invalid envelopes and duplicate identifiers are quarantined.
Batch identifiers are unique. Batch writes are transactional. The caller owns
source retrieval, source authentication, legal review, licensing and retention.

## Scale
The default batch size is 1,000; the maximum is 500,000. Internal chunks are capped at 1,000 records, duplicate tracking is bounded to the current chunk, and SQLite connections are explicitly closed. Records are consumed from
an iterable in bounded chunks rather than materialized as one list. A production
deployment must additionally plan database indexes, backup/restore, retention,
disk capacity, access control and monitoring.

## Safety boundaries
This module does not fetch external sources, authenticate source URLs, parse law,
verify legal effect, establish copyright or AI-training rights, or certify
completeness. Synthetic fixtures in tests are not Czech legal documents.
The returned flags for legal content, validity and source authenticity remain false.

## Verification
Offline tests include a 500,000-record synthetic throughput scenario. The test
suite must be run in the target environment before performance or reliability
claims are made.
