# CZ LEGAL CORPUS — 500,000-RECORD BULK INGESTION PLAN

Status: ingestion specification only; no legal records are fabricated or counted as imported.
Target: up to 500,000 verified judgment/document records, subject to source availability, deduplication, licensing, and actual API counts.
Branch: feature/asia-world-core-x

## 1. Scope

Build a repeatable, resumable bulk-ingestion pipeline for Czech judicial decisions (judikatura), with links to the legislation applicable on the decision date. Do not generate placeholder judgments, invented docket numbers, synthetic holdings, or guessed legal citations.

The 500,000 figure is a capacity/collection target, not a claim that 500,000 source records exist in the selected public feeds or have already been downloaded.

## 2. Authoritative and public sources

### Ministry of Justice — anonymized decisions of district, regional and high courts
Public open-data REST API:
- Years: https://rozhodnuti.justice.cz/api/opendata
- Months: https://rozhodnuti.justice.cz/api/opendata/{year}
- Days: https://rozhodnuti.justice.cz/api/opendata/{year}/{month}
- Decisions for a day: https://rozhodnuti.justice.cz/api/opendata/{year}/{month}/{day}
- The day endpoint is paginated at 100 decisions per page; page numbering starts at 0.
- Fetch the detail URL returned by the source for each decision. Preserve source identifiers and source URLs.

Official documentation: https://rozhodnuti.justice.cz/opendata/

### e-Sbírka — Czech legislation and time versions
- Portal: https://e-sbirka.gov.cz/
- REST API information and registration: https://e-sbirka.gov.cz/restful-api
- API base: https://api.e-sbirka.gov.cz
- API access requires registration and an access key. Do not commit keys or credentials.
- Import legislation as a separate corpus and link judgments to legal acts/provisions only when supported by source evidence.

## 3. Record schema

Each source record must preserve, where supplied:
- record_id (stable internal ID)
- source_system
- source_record_id
- source_url
- court_name and court_level
- docket_number (spisová značka), exactly as published
- decision_date
- publication_date
- document_type
- anonymized_full_text or source-provided document reference
- legal_provisions_cited[]
- cited_decisions[]
- language
- retrieval_timestamp
- source_payload_sha256
- content_sha256
- anonymization_status
- verification_status
- duplicate_of (nullable)
- metadata_completeness
- rights_and_reuse_notes

Never infer a docket number, court, date, holding, legal provision, or missing text. Store null plus an explicit missing-field status when the source omits a field.

## 4. Ingestion requirements

1. Discover years, months, and days from the source indexes; do not hardcode a presumed date range.
2. Enumerate every page for each day, beginning at page 0, using the source's pagination metadata/links.
3. Persist a checkpoint after every page so the job can resume safely.
4. Fetch details only through URLs returned by the official source.
5. Apply bounded concurrency, retries with backoff, request timeouts, and source rate-limit compliance.
6. Keep the raw source payload immutable; normalize into a separate structured record.
7. Deduplicate by source ID first, then by normalized docket/court/date and content hash. Never discard conflicting source variants silently.
8. Validate schema, hashes, required source provenance, and date formats.
9. Record failed, unavailable, restricted, and malformed items in an error ledger.
10. Generate a signed-off coverage report: source, years covered, counts discovered, downloaded, parsed, rejected, duplicate, missing detail, and last successful checkpoint.

## 5. Legal accuracy safeguards

- Source text and metadata are not legal advice.
- Do not assert that a judgment is binding precedent unless its legal status is independently verified.
- Keep court decisions separate from statutes and regulations.
- Link a judgment to the version of a statute effective on the relevant date, not merely the current consolidated text.
- Keep source text, normalized text, extracted citations, and human-reviewed annotations distinguishable.
- Preserve anonymization; do not attempt re-identification.
- Respect source terms, personal-data rules, and any restrictions on redistribution. Store source URLs and permitted metadata if full-text redistribution is not authorized.

## 6. 500,000 target and completion criteria

The target is reached only when 500,000 distinct, source-backed records have been successfully fetched, parsed, deduplicated, provenance-checked, and included in a reproducible coverage report. The target must not be reached by padding with synthetic records.

This Ministry of Justice feed covers anonymized decisions of district, regional and high courts. It does not by itself prove complete coverage of the Supreme Court, Supreme Administrative Court, Constitutional Court, historical collections, or every court decision ever issued. Those sources require separate adapters and their own coverage reports.

## 7. Repository layout proposal

- data/legal/cz/judgments/raw/ — optional local-only raw payloads; do not commit bulk payloads by default
- data/legal/cz/judgments/normalized/ — partitioned exports; commit only if repository size and licensing permit
- worldcore/legal_ingestion/ — source adapters, validators, deduplication, checkpoints
- tests/legal_ingestion/ — pagination, retry, provenance, deduplication, and resume tests
- reports/legal_ingestion/ — dated coverage reports, without secrets or personal data

Large datasets should be stored in an appropriate data store/object storage, not as hundreds of thousands of individual Git commits or oversized Git blobs. GitHub should hold the importer, schemas, tests, source manifests, and compact coverage reports.

## 8. Acceptance tests

- Resume after interruption without losing or duplicating records.
- Page enumeration includes page 0 and all subsequent pages.
- A repeated source record is idempotent.
- Conflicting records are retained for review, not silently overwritten.
- Every imported record has source provenance and a payload/content hash.
- Missing source fields remain explicitly missing.
- No credentials appear in source, logs, fixtures, or commits.
- Counts in the report reconcile: discovered = imported + rejected + pending (with duplicates reported separately according to the documented counting rule).

## 9. Current status

This commit creates the ingestion plan only. It does not import 500,000 judgments, does not claim complete Czech case-law coverage, and does not change or enable GitHub Actions. The next implementation work is the source adapter, checkpoint store, normalization/validation pipeline, and local tests.
