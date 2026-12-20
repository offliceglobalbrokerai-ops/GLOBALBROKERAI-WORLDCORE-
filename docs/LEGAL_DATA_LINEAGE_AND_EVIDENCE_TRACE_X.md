# Legal Data Lineage and Evidence Trace X

## Purpose
Every legal, historical, court, treaty, jurisdiction, and archival assertion must be traceable to the exact source item and the transformation that produced the stored record. This specification extends the existing source catalogues, append-only historical registries, and bounded JSONL importer; it does not replace them.

## Core rule
A record without source provenance is not an evidence-backed legal record. It may exist only as an explicitly labelled research lead or synthetic test fixture. No source, date, case number, court identity, judge, legal conclusion, or relationship may be inferred silently.

## What is committed to GitHub
GitHub stores:
- schemas, importer code, validators, tests, source catalogue definitions and documentation;
- source registry entries and stable source identifiers;
- source snapshot manifests, retrieval timestamps, source version/ETag where available, content hashes and licence/access assessments;
- batch manifests, import receipts, rejected-record reports, coverage reports and review decisions;
- small synthetic fixtures only.

GitHub must not be used as the bulk store for full judgment corpora, scanned archival files, restricted case files, personal data, credentials, or files whose licence does not permit redistribution. Those objects remain in controlled local/database/object storage. Their immutable object ID, URI, SHA-256, access class, rights basis and retention metadata are committed to the repository manifest. This preserves a complete trace without copying restricted material into Git.

## Required provenance chain
Every imported record must resolve this chain:

source institution/repository
-> source catalogue entry
-> source snapshot or retrieval event
-> source document/item
-> extracted source record
-> transformation/parser run
-> normalized record
-> review/verification event
-> dataset batch and import receipt
-> downstream citation/use.

Each edge must use stable IDs. A missing edge is a coverage gap, not a reason to fabricate metadata.

## Required source trace fields
- source_trace_id: immutable ID for this provenance chain;
- source_registry_id: controlled source catalogue identifier;
- source_record_id: identifier assigned by the source, if any;
- source_uri: canonical source location or controlled storage URI;
- source_snapshot_id: immutable retrieval snapshot;
- retrieved_at: timezone-aware UTC timestamp;
- source_published_at / source_modified_at: when supplied by source;
- source_version / source_etag: when supplied by source;
- source_document_sha256: hash of original bytes where available;
- source_media_type and source_language;
- access_status: public, restricted, closed, unknown;
- rights_status: permitted, restricted, prohibited, unknown;
- rights_basis: exact licence, statute, archive terms or documented assessment;
- privacy_review_status and anonymization_status;
- parser_name, parser_version, extraction_method and run_id;
- transformation_steps: ordered, versioned steps with input/output hashes;
- evidence_locator: page, folio, paragraph, XML path, JSON pointer, table row or byte range;
- evidence_quote_or_excerpt: only where legally permissible; otherwise locator only;
- confidence and verification_status;
- reviewer_id and reviewed_at when human review occurs;
- parent_record_ids and derived_record_ids;
- batch_id, batch_line_number, import_receipt_id;
- correction/supersession events without overwriting prior evidence.

## Source and assertion status
Allowed evidence statuses:
- primary_source_seen
- official_source_metadata_only
- archival_finding_aid
- secondary_source_documented
- research_lead_unverified
- synthetic_fixture

Allowed verification statuses:
- pending
- machine_extracted
- reviewed
- verified_against_original
- disputed
- rejected

A successful technical import does not certify the truth of a legal assertion. A hash proves byte identity, not authenticity or legal validity.

## Court decision-specific rules
Keep separate:
- court identity and its dated institutional version;
- original court name and normalized court ID;
- original docket/spisová značka exactly as published;
- normalized docket search key;
- ECLI, if assigned;
- case number and file number, if both exist;
- decision date, publication date and legal-effect date;
- decision type and instance;
- panel, presiding judge, rapporteur, individual judges and clerk as distinct roles;
- anonymized parties and procedural roles;
- operative part, reasoning, cited provisions and citations to other decisions;
- source text, OCR text, normalized text and human-reviewed transcription.

Never infer judge membership from the court's staffing list or infer a decision's author from the panel. Never reverse anonymization or enrich parties with external identity data. Record only lawful, source-supported personal data.

## Historical and institutional lineage
Court predecessor, successor, merger, split, renaming, reorganization and jurisdiction transfer are separate relation types. Each relation requires an effective interval, legal/source basis, source locator, reviewer and verification status. Institutional similarity is not proof of legal succession.

## Import and release gates
1. Verify source and source terms before retrieval.
2. Snapshot source metadata and calculate hashes.
3. Validate source trace and schema before normalization.
4. Preserve raw values alongside normalized values.
5. Reject conflicting stable IDs; never silently overwrite.
6. Record all parser and transformation versions.
7. Run deduplication using source ID, ECLI, court+docket+date and content hash as separate signals; do not merge on a weak match alone.
8. Generate a batch manifest with expected, received, committed, duplicate, rejected and quarantined counts.
9. Reconcile all counts and verify every record has a source trace.
10. Review privacy, access and reuse rights before publication or model training.

## Coverage reporting
Always report separate counts for:
- source catalogue entries;
- source snapshots;
- source documents discovered;
- metadata records retrieved;
- full-text records retrieved;
- records normalized;
- records verified against originals;
- records imported;
- duplicates, rejected and quarantined records;
- records unavailable or access-restricted.

Never describe a source catalogue or a dataset-card count as an imported corpus. Never claim complete national/historical court coverage unless a documented source census supports that claim.

## Storage and audit
The source repository contains the reproducible code and manifests. The controlled corpus store contains the actual large or restricted payloads. Each batch has a signed or otherwise integrity-protected manifest and SHA-256 inventory. Corrections are append-only events that point to the superseded record and preserve the original source snapshot.
