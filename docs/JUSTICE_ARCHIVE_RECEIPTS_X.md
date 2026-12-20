# Justice.cz page archive receipts

## Purpose
Create a reproducible metadata receipt for each successfully retrieved JSON page. A receipt records the exact response-byte SHA-256, byte length, requested and final URI, HTTP status, content type, ETag, Last-Modified, retrieval timestamp, page number, record count, source-schema status, licensing status, and anonymization status.

## Data separation
- The transport envelope retains exact response bytes in memory.
- `build_page_archive_receipt` emits metadata only.
- This module does not write raw bodies to disk, upload them to GitHub, or retain case texts.
- `source_verified`, `legal_reuse_approved`, and `payload_persisted` remain false until independently established by later controlled processes.
- The default schema, license, and anonymization labels are explicitly provisional.

## Required next controls
1. Verify the live API response envelope and record mapping against actual HTTP responses.
2. Define a local encrypted/raw-snapshot store with retention, access control, and deletion policy before preserving source payloads.
3. Independently review reuse terms and AI-training rights for each source and dataset version.
4. Reconcile page record counts with source-declared daily counts and report missing pages, duplicates, quarantines, and verified unique decisions separately.

No live requests, source imports, or legal-rights determinations are performed by this receipt module.


## Local audit runner
The `worldcore-audit-justice` command traverses the selected year catalogue and processes a bounded number of calendar days by default. It writes:
- one JSONL file containing metadata-only page receipts;
- one JSON summary with source-declared versus retrieved counts, duplicate fingerprints, and mismatching dates.

The runner does not persist decision texts or raw HTTP bodies. The default limit is 10 calendar days; use `--max-days 0` only for an intentional full traversal. A run is complete only for the selected days that reached a terminal empty page. Counts are source records and raw-record fingerprints, not verified unique judicial decisions. The current record envelope and field mapping remain provisional until checked against live responses.


## Calendar catalogue provenance
The local audit runner also emits receipts for the year, month, and day catalogue responses, not only decision pages. Each catalogue receipt records its hierarchy level and parent year/month. The run summary adds the sum of source-declared counts for the selected days. These values remain source-declared/retrieved record counts and raw JSON fingerprints; they are not certified counts of unique court decisions.


The JSONL receipt stream is ordered with calendar catalogue receipts first (years, then each traversed month's days catalogue), followed by decision-page receipts for processed dates. The summary's `receipts_written` includes both catalogue and decision-page receipts.
