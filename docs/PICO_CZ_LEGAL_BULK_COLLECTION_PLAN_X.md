# PICO — Czech Legal Corpus Bulk Collection Plan X

**Repository:** `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`  
**Branch:** `feature/asia-world-core-x`  
**Status:** collection plan committed; source inventory exists; no claim of downloaded legal payloads.

## 1. Collection objective

Build a verifiable, time-indexed archive of Czech legal acts across every available collection, year and month, including repealed acts, original promulgated texts, all available time versions, amendment acts, amendment points, related documents and territorial regulations. Link each act and provision to relevant court decisions where evidence supports the link.

The machine-readable topical taxonomy is maintained in `data/catalogs/cz_legal_domain_catalog_x.json` (31 top-level domains and 213 subdomains at initial publication). A legal act may belong to multiple domains. Classification must retain its evidence and confidence; it must not change the authoritative source metadata.

## 2. Primary bulk source and current known state

Primary source index: https://opendata.eselpoint.gov.cz/datove-sady-esbirka/  
Official portal: https://e-sbirka.gov.cz/  
Official open-data/API information: https://zakony.gov.cz/otevrena-data-a-verejna-api-systemu-esbirka-od-15-ledna-2024  
REST manual: https://opendata.eselpoint.cz/dokumentace/Prirucka_REST_API_e-Sbirka.pdf

Project snapshot: `data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json`.

- 45 JSON-LD gzip dataset files are catalogued.
- The snapshot marks all 45 files `downloaded: false`, with no SHA-256 values.
- Therefore the current verified downloaded count for this inventory is **0 of 45**.
- A catalogue entry, reported file size, API description or repository commit is not a downloaded legal record.
- Recheck the live source index and its checksums before each collection run.

The Ministry's public information says individual acts can be downloaded as open data and via public API; API access requires registration/approval. See the official source page above. The published documentation also describes direct download services for legally binding/verified versions and related documents.

## 3. Bulk acquisition order

### Batch A — core act identity and complete text
1. `002PravniAkt.jsonld.gz` — legal act identity/catalogue.
2. `001PravniAktZneni.jsonld.gz` — legal-act versions.
3. `003PravniAktZneniFragment.jsonld.gz` — version text fragments.
4. `004PravniAktFragment.jsonld.gz` — act fragments.

### Batch B — change history and graph
5. `007PravniAktKonsolidacniVazba.jsonld.gz` — consolidation/version relationships.
6. `008PravniAktOdkaz.jsonld.gz` — legal references.
7. `009PravniAktSouvisejiciDokument.jsonld.gz` — related documents.
8. `005PravniAktKomentarFragmentu.jsonld.gz` — fragment comments/annotations.
9. `006PravniAktMetadata.jsonld.gz` — supplementary metadata.

### Batch C — collection chronology and official copies
10. `011PravniAktRocnikSbirky.jsonld.gz` — collection years and acts by year.
11. `010PravniAktBinarniSoubor.jsonld.gz` — binary document references.
12. `043PravniAktDigitalniReplika.jsonld.gz` — digital replicas.

### Batch D — dictionaries and legal taxonomy
13. `012`–`029` dictionaries for collections, fragment/version types, act categories, territorial validity, relationship types, promulgation status, amendment instructions and related-document types.
14. `030`–`040` CzechVOC concepts, definitions, terms and hierarchy/related-term relationships.
15. `041`–`045` remaining act-type, EU compatibility and content-template dictionaries.

The numeric prefixes above refer to the matching filenames in the source snapshot. The exact live filenames, sizes, modification times, schemas and reuse terms must be revalidated at download time.

### Critical coverage limitation from the official OpenData manual

The official OpenData manual states that the published JSON-LD distributions include legal acts and related metadata only when the structured-document status is one of: `DEPUBLIK`, `PUBLIKOV`, `STORNO`, `PREDOPRAV` or `DALSINOV`. Therefore the 45-file OpenData bundle must **not** be assumed to contain every internal workflow state or every source object held by e-Sbírka. It is an important bulk corpus, but completeness must be measured against the public catalogue/API and individual official act endpoints. Preserve the status code and its meaning on every record; report missing/unpublished/depublished states separately. Official documentation: https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.pdf (dataset descriptions, including datasets 4, 6, 8, 10 and 11).

## 4. Year/month coverage ledger

The e-Sbírka REST manual documents a chronological registry that lists available years and groups acts by month. Use that official chronology as a discovery and reconciliation index. Do not infer missing months from gaps in a local dataset.

For every collection and every year in the source's available range, maintain twelve explicit month rows (01–12). Each row must include:

- collection code, year, month;
- source catalogue count, if exposed;
- discovered act IDs and unique act IDs;
- downloaded payload count and total bytes;
- rejected and duplicate counts;
- empty-month confirmation (only when the official source was checked);
- source snapshot timestamp and source response hash;
- import batch ID, SHA-256 manifest and validation report;
- legal-text/version coverage and rights review status;
- terminal status and any exception reason.

Allowed month states: `not_checked`, `discovered`, `downloaded`, `verified_empty`, `partial`, `blocked_source`, `blocked_rights`, `failed_validation`, `complete`.

A year is complete only when all twelve months are terminal and reconciled for every applicable collection. A month with no published acts is complete only after an authoritative empty result is captured and hashed.

## 5. Per-act and per-version requirements

Preserve the source payload unchanged. Normalize into a separate representation with:

- stable source identifier and ELI/official URI where supplied;
- collection code, year, issue/number and act number;
- official title, act type and territorial/jurisdiction scope;
- promulgation date, validity interval and effectiveness interval;
- original promulgated text and every available time version;
- amendment acts, amendment instructions and affected provisions;
- repeal/suspension/annulment status where source evidence exists;
- fragment identifiers, fragment order and parent-version relationships;
- associated explanatory reports and other related documents;
- source URL, retrieval time, raw file SHA-256 and parser version;
- rights/reuse statement and verification status.

Never overwrite historical text with a later consolidated version. Keep every version as an immutable record and represent succession with explicit temporal relationships.

## 6. Storage and Git policy

- Keep large raw source payloads outside ordinary Git history (local disk/USB or approved object storage).
- Commit only schemas, source snapshots, downloader/importer code, small manifests, checksums, validation summaries and documentation.
- Do not use GitHub Actions for downloads or tests.
- Downloads must be resumable and idempotent; verify size and SHA-256 before parsing.
- Write to a temporary filename, validate, then atomically promote to the raw-data store.
- Never put API keys or credentials in Git, manifests, logs or commit messages.
- Record source-specific licence, database rights, privacy constraints and any restrictions before redistribution or commercial use.

## 7. Compatibility warning

The official e-Sbírka documentation describes a transition period in which identifiers and data structures may change through **15 January 2027**. Therefore the importer must be schema-versioned and tolerant of unknown fields, and the production adapter must be checked against the then-current official OpenAPI/schema before relying on fragment identifiers. Do not assume the 2026 snapshot schema is permanently stable.

## 8. Required validation gates

1. Download integrity: expected size when published, gzip integrity, SHA-256.
2. Parse integrity: JSON-LD parse, context resolution, required-field checks.
3. Identity integrity: stable-ID uniqueness and duplicate report.
4. Temporal integrity: valid date intervals and explicit version succession.
5. Text integrity: fragment ordering and reconstructed-text hash where possible.
6. Relationship integrity: all referenced act/version/fragment IDs resolved or recorded as external/unresolved.
7. Monthly reconciliation: source count versus imported unique records.
8. Rights/privacy review: recorded separately from technical validity.
9. Reproducibility: parser version, source snapshot and import receipt retained.

## 9. Current completion statement

At the time this plan was committed:
- taxonomy: committed;
- 45-file e-Sbírka source inventory: catalogued in repository;
- e-Sbírka payload downloads confirmed by the inventory: **0/45**;
- live API retrievals confirmed by this plan: **0**;
- legal acts imported from this e-Sbírka inventory: **0 confirmed**;
- complete year/month coverage: **not yet established**.

These figures must be updated only from actual download receipts and validated import reports.

## 10. Next execution sequence

1. Re-fetch the live official source index and compare it with the 45-file snapshot.
2. Confirm current file list, sizes, last-modified values, schemas and reuse terms.
3. Download small dictionaries and catalogue/act identity files first.
4. Verify hashes and parse into a staging database.
5. Reconcile act identities against the chronological year/month registry.
6. Download the larger version and fragment datasets in resumable batches.
7. Build immutable version histories and provision-level relationships.
8. Add local/regional collections and historical pre-1918 sources as separate source families.
9. Publish a machine-readable import receipt; only then report actual counts.


## 11. Local staging importer and month ledger

The repository now includes:
- `scripts/import_esbirka_open_data.py` — streams JSON-LD arrays with optional `ijson` into a local SQLite staging database, stores each raw source item and its payload SHA-256, and writes dataset import receipts.
- `requirements-legal-ingest.txt` — optional streaming parser dependency.
- `scripts/init_legal_month_coverage.py` — creates twelve explicit `not_checked` month rows per requested year and collection.
- `scripts/validate_legal_staging_db.py` — read-only SQLite integrity, foreign-key and import-receipt validator.
- `schemas/pico_cz_legal_monthly_coverage.schema.json` — coverage-ledger record schema.
- `schemas/pico_cz_legal_act_record.schema.json` — normalized legal-act record schema.
- `docs/PICO_ESBIRKA_IMPORT_OPERATIONS_X.md` — local download/import runbook.
- `tests/test_esbirka_bulk_downloader.py` — offline tests for downloader integrity, source identifiers, SQLite staging schema and month-ledger generation.

These files have been committed but have **not** been executed against live e-Sbírka payloads in this work session. The tests have been authored but not executed here; no test-pass claim is made. The importer currently preserves source entities as raw JSON records; complete predicate-to-normalized-field mapping and monthly reconciliation remain subsequent implementation steps.
