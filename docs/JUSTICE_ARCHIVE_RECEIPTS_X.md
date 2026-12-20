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
