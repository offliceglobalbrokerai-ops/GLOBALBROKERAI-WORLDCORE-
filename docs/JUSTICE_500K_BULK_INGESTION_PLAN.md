# Justice 500k bulk-ingestion plan

Status: implementation plan only; no claim that 500,000 decisions have been downloaded or imported.
Target branch: feature/asia-world-core-x
Execution policy: local-first; no GitHub Actions; no cloud dependency.

## 1. Scope and source limits

The Ministry of Justice Open Data portal documents a REST API:
- year catalogue: https://rozhodnuti.justice.cz/api/opendata
- month catalogue: /api/opendata/{year}
- day catalogue: /api/opendata/{year}/{month}
- decisions for a publication day: /api/opendata/{year}/{month}/{day}?page={n}
- page numbering starts at 0 and the documented page size is 100.
- daily rows provide basic decision metadata and a detail link.

Official documentation: https://rozhodnuti.justice.cz/opendata/

This source publishes anonymized decisions from district, regional and high courts. It is not proof of complete coverage of the Supreme Court, Supreme Administrative Court, or Constitutional Court. Those require separate source adapters and source-specific identity checks.

## 2. Meaning of the 500,000 target

500,000 is a processing target, not a source-confirmed count and not a completed import.
Do not convert catalogue-declared counts into imported, unique, verified decisions.
Track these independently:
- declared_by_source
- list_pages_fetched
- raw_rows_fetched
- unique_raw_rows
- detail_bodies_fetched
- detail_bodies_hash_verified
- canonical_records_validated
- canonical_records_promoted
- quarantined
- duplicate_source_rows
- rights_reviewed
- legal_reuse_approved

A count is complete only when all required pages for the selected date range have been fetched, including the terminal empty page, and the retrieved count has been reconciled with source declarations. A successful list-page audit is not a successful full-text import.

## 3. GitHub is the code and control plane, not the 500k document warehouse

Commit to Git:
- adapters, parsers, schemas, validators and tests;
- source registry and versioned ingestion configuration;
- small manifests, batch summaries, checksums and audit reports;
- reproducible local run instructions.

Do not commit hundreds of thousands of decision bodies or raw HTTP payloads to ordinary Git history. Store raw bytes in a user-selected local archive directory with content hashes and sidecar manifests. Keep the repository free of generated corpora and credentials. Do not introduce GitHub Actions, cloud storage, billing, or external AI dependencies.

## 4. Batch design

The operator may request a total target of 500,000 records, but execution must be divided into resumable deterministic batches:
- one batch is a bounded date range or a bounded set of source days;
- process at most 100 source rows per API page;
- checkpoint after every successfully archived page;
- use stable batch IDs derived from source, date range and configuration hash;
- persist the requested URI, final URI, HTTP status, Content-Type, retrieval timestamp, response headers, byte count and SHA-256;
- never overwrite an existing raw archive object;
- on restart, verify existing bytes and manifest before skipping;
- stop and quarantine a day if page payloads repeat, page sequence is incomplete, declared and retrieved counts disagree, or source identity changes unexpectedly;
- enforce rate limits and bounded concurrency; default concurrency must be conservative and configurable;
- retry only transient network/server failures with bounded exponential backoff; never retry malformed payloads as if they were transient.

A suggested initial operational chunk is 5,000 source rows (50 full pages), then increase only after local disk, memory, integrity and source-rate tests. The 500,000 target therefore remains 100 such chunks, not one enormous in-memory operation.

## 5. Required pipeline stages

1. Discover source years, months and days; preserve raw catalogue responses.
2. Enumerate every daily page; preserve raw page bytes and receipts.
3. Validate source rows and compute stable source fingerprints.
4. Probe detail links independently. Do not assume an undocumented detail route is stable.
5. Verify detail response status, exact requested/final URI policy, media type, byte limit and SHA-256.
6. Parse detail content with a versioned extractor only after the response contract is confirmed.
7. Keep raw source identifiers separate from normalized case-file and docket identifiers. Never infer one from the other.
8. Build canonical records against schemas/court_decision_record_v2.schema.json.
9. Validate source provenance, court identity, dates, decision type, identifier classification and procedural links.
10. Quarantine uncertain records; promote only records passing all required checks.
11. Review source terms and rights separately. Public availability is not blanket permission for redistribution, commercial reuse or AI training.
12. Produce a final reconciliation report with counts for every stage.

## 6. Current repository baseline and blockers

The repository already contains raw-response archival and a metadata-only Justice audit runner. The audit runner writes receipts and summaries; it does not import normalized decision records into the canonical database. The raw archive records legal_reuse_approved=false and source_verified=false by default.

A community OpenAPI example for a final-document detail route is not an official route contract. A detail endpoint, response media type, payload structure and permitted reuse must be verified before bulk detail retrieval or canonical promotion.

The identity verifier currently does not authorize canonical promotion. Parser metadata supplied to it is not evidence that a production parser exists or that extraction was performed.

Therefore:
- imported canonical decisions: 0 confirmed by this plan;
- verified full-text detail records: 0 confirmed by this plan;
- legally approved reuse: 0 confirmed by this plan;
- 500,000 target: not yet executed.

## 7. Acceptance gates before a 500k run

- [ ] Official list-page API contract verified against live responses.
- [ ] Detail-link contract verified from official source responses.
- [ ] Content-Type and payload format confirmed for every detail variant.
- [ ] Terms and legal basis for storage, redistribution and intended commercial/AI use reviewed.
- [ ] Local disk capacity and backup/restore tested for the projected raw corpus.
- [ ] Idempotent restart tested after forced interruption at page and day boundaries.
- [ ] Duplicate and pagination-gap detection tested.
- [ ] Parser versioned and tested on a reviewed sample across courts, years and decision types.
- [ ] Canonical schema validation and quarantine path tested.
- [ ] Procedural-link extraction validated; no link inferred from matching case-number text alone.
- [ ] Full local test suite passes in the supported Python environment.
- [ ] A pilot batch reconciles source-declared, fetched, unique, detailed, validated and promoted counts.

## 8. Required output for each batch

Each batch must produce:
- batch manifest (configuration hash, source range, adapter/extractor versions);
- page receipts and raw SHA-256 values;
- per-day reconciliation;
- duplicate and quarantine report;
- detail-probe report;
- canonical validation report;
- rights status report;
- resumability checkpoint;
- final summary with explicit count definitions.

No report may label a record as downloaded, verified, imported, or legally reusable unless that exact stage has succeeded.


## 9. Deterministic batch planner implementation

Implemented in `worldcore/justice_bulk_batch_planner.py` with tests in `tests/test_justice_bulk_batch_planner.py`.

The planner groups whole publication days up to a configurable declared-record target (default 5,000). It sorts dates, rejects duplicate days and invalid parent dates, accepts only the official HTTPS API namespace, derives deterministic batch IDs from canonical plan input, and isolates any single day larger than the target instead of splitting its pagination unit.

Planner output labels every batch `planned_not_fetched`, and the plan labels itself `plan_only`. Imported and verified counts remain zero. This module is not a downloader and does not change the ingestion status.

Tests cover grouping, oversized days, deterministic IDs, duplicate dates, parent-date mismatch, URI scope and invalid target values. Tests are added but have not been executed in this commit.


## Restartable page downloader implementation

Implemented on branch `feature/asia-world-core-x`:

- `worldcore/justice_bulk_downloader.py` provides sequential (concurrency=1) day-page retrieval.
- Every page response is persisted through the immutable raw archive before an atomic checkpoint update.
- Checkpoints record the contiguous page number, requested URI, row count, canonical payload fingerprint and raw-body SHA-256.
- Resume verifies every previously checkpointed body and manifest before requesting the next page.
- A terminal empty page is archived and checkpointed; a completed day can be reopened idempotently without another source request.
- Repeated canonical page payloads, URI mismatches, malformed checkpoints, missing/tampered archive pairs and page-limit exhaustion fail closed.
- The downloader reports source-row counts only. It explicitly reports zero canonical imports and zero verified decisions.
- Requests are sequential and support a configurable minimum interval. This is intentionally conservative; no parallel request fan-out is enabled.

Added `tests/test_justice_bulk_downloader.py` for terminal-page handling, restart, tamper detection, repeated-page detection, idempotent completion and checkpoint identity mismatch.

**Validation status:** source and test files were written and fetched back from GitHub. Tests have not been executed in a local Python environment. No live Justice API download was run. The downloader is an implementation component, not evidence that any court decisions have been imported or verified.


## Sequential bulk executor implementation

Added `worldcore/justice_bulk_executor.py` and `tests/test_justice_bulk_executor.py`.

The executor consumes the deterministic planner output and runs each batch/day sequentially. It writes an atomic execution-state file under the local archive's `_control` directory after starting a batch, after every completed day, and after failures. The plan's canonical SHA-256 binds the state file to the exact plan; a changed plan is not silently resumed.

Before execution, it validates batch identities, duplicate dates, ISO calendar coordinates and the exact canonical page-zero URI for each date. It delegates page-level persistence and resume integrity checks to the downloader. A completed day is revalidated from its archive checkpoint without refetching source pages. Count mismatches remain explicit reconciliation states; they do not stop being raw-source rows and do not become verified decisions.

The executor is intentionally single-threaded and sequential. It reports raw downloaded row counts separately from canonical imports and verified decisions, both of which remain zero.

**Validation status:** executor and tests were committed and fetched back from GitHub. Local pytest/ruff execution and live API execution have not been performed. The executor is not evidence that the planned corpus has been downloaded.

### Terminal checkpoint consistency hardening

A follow-up review identified a fail-closed gap: a checkpoint could contain an archived empty page while its terminal flag was false. The downloader now rejects that contradictory state instead of attempting to continue pagination. A regression test mutates the terminal flag and expects resume to stop. The downloader and test were fetched back from GitHub after the change. The test has not been executed locally; no live source download was performed.

### Empty-plan rejection

The bulk executor now rejects a plan whose `batches` array is empty. This prevents a zero-work plan from being reported as a completed raw download. A regression test covers the rejection before any fetch or archive work. The executor and test were written and fetched back from GitHub; local execution remains pending.

### Execution-state validation hardening

The executor now validates persisted state more strictly before resuming: top-level execution status, batch status and structure, day-result shape, non-negative raw-row counts, terminal/count flags, and zero-import/zero-verification/legal-reuse invariants. It rejects malformed saved day results rather than allowing corrupted values to reach status aggregation. The overall execution status also remains `in_progress` if any batch is not in a completed raw-download state. A regression test alters a saved day result and expects resume to fail closed. Code and test were committed and fetched back; local test execution is still pending.

### Completed-run archive revalidation test

Added an executor integration regression test that first completes a simulated day download, then tampers with an archived page body while leaving the execution state marked complete. A subsequent resume must fail closed during downloader checkpoint verification and must not issue a replacement network request. This verifies that a completed execution-state flag is not accepted as a substitute for rechecking archived bytes and manifests. The test is committed and fetched back; it has not yet been executed locally.

### Strict page-checkpoint field validation

The downloader now requires page numbers to be exact integers (booleans are rejected), record counts and archived byte lengths to be non-negative integers, and both payload and raw-response fingerprints to be 64-character lowercase SHA-256 hex strings. Added a regression test proving that a boolean page number cannot pass as integer page zero. The downloader and test changes were committed; local test execution remains pending.


### Raw archive filesystem hardening

The raw archive now rejects symbolic links and non-directory objects at the per-batch and per-record-kind directory paths. Existing body and manifest entries are accepted only when they are regular files without following symlinks. After an immutable hard-link entry is created, the containing directory is fsynced so the directory-entry update is durably requested from the filesystem. Regression tests cover a symlinked batch directory and a symlinked existing body.

The archive root itself remains operator-selected and may be a platform-managed path; this hardening applies to the archive's child directories and archived entries. Local test execution is still pending.


### Incomplete archive-pair preservation

Archive existence checks now use lstat-based entry detection, so even a broken symbolic link is treated as an existing object and fails closed instead of being mistaken for an absent file. If body creation succeeds but manifest creation fails, the body is retained as an incomplete pair for operator review; the archive no longer automatically unlinks data during rollback. Added regression tests for broken-symlink detection and preservation after a simulated manifest-write failure. These tests are committed but have not been executed locally. Incomplete pairs are not resumable: a later attempt detects the one-sided entry and stops for manual quarantine or repair.


### Full source-manifest identity verification

Resume validation for ordinary JSON archive entries now compares the complete expected manifest, not only the body digest, byte count and filename. This detects tampering with requested/final URI, HTTP metadata, source headers, timestamps and archive identity. A malformed JSON manifest whose root is not an object is rejected cleanly. Added regression tests for forged source URI metadata and a non-object manifest. Tests have not been executed locally.


### Checkpoint filesystem hardening

Checkpoint persistence now rejects a checkpoint target that is not a regular file and rejects symlinked checkpoint directories. Atomic checkpoint replacement is followed by a directory fsync to improve durability of the directory-entry update. Added regression tests for a symlinked checkpoint file and a symlinked checkpoint directory. These tests are committed but have not been executed locally. This protects against accidental or malicious path redirection; it does not provide a multi-process lock, so the downloader remains single-writer and must not be run concurrently against the same archive batch.


### Executor single-writer and state-file hardening

The bulk executor now acquires an archive-wide exclusive lock in _control/executor.lock before loading or changing execution state. If a lock already exists, execution stops without fetching; it is never auto-deleted as potentially stale, so an operator must verify that no process is active before removing it. Lock creation uses exclusive creation and no-follow where supported, and lock cleanup checks the original device/inode identity. Execution-state paths and files reject symlinks/non-regular objects. Atomic state replacement is followed by a directory fsync. Regression tests cover an existing lock (no network calls) and a symlinked state file. These tests are committed but have not been executed locally. The lock is archive-wide, intentionally preventing simultaneous executor runs against a shared archive root.


### Missing archive-root creation regression

A cross-component review found that the new real-directory guards used non-recursive mkdir calls. That would reject a valid first run when the operator-selected archive root or batch directory did not yet exist. Both guards now create missing parent directories before checking the final directory object, and regression tests cover a fresh archive root for both the page downloader and bulk executor. Local execution remains pending.


### Persisted day-result reconciliation invariants

Execution-state loading now cross-checks each saved day result rather than validating its fields independently. It requires a positive archived-page count, a terminal empty page, exact integer row/declaration counts, a count-match flag consistent with those counts, a raw-archive completion marker, exact zero canonical/verified counts, no legal-reuse approval, and an execution status consistent with reconciliation. A regression test for a forged count-match flag was added. Tests remain unexecuted locally.


### Planner-to-executor aggregate integrity

The executor now verifies planner metadata against the actual batch/day contents before acquiring the execution state: source and adapter identity, target size, batch count/order, day count, date range, per-batch declared total, per-batch deterministic digest and ID, oversized-day flag, calendar-day total, global declared total, and plan-only zero-import status. This prevents a modified summary or batch identity from being accepted as a valid plan. Parameterized regression tests cover altered global totals, per-batch totals, batch digests, and calendar-day counts. Tests have not been executed locally.


The plan validator also rejects booleans masquerading as integer import counters or per-batch declared totals. Python treats bool as a subclass of int, so these fields now require exact integer types; regression tests cover false-valued import/verification counters.


### Resume-state binding to the immutable plan

Persisted execution state is now checked against the exact batch-to-day mapping from the plan. Every stored day must be an expected day and its declared count must equal the plan's count. A batch cannot claim clean completion unless every planned day is present, terminal, and reconciled; a reconciliation-mismatch status requires at least one real count mismatch. A top-level completed status requires every planned batch to be complete and must agree with the batch statuses. Interrupted but internally valid partial states remain resumable. Synthetic regression cases cover forged day counts, forged batch completion status, and inconsistent top-level state. Tests have not been executed locally.


### Chronology and target-size enforcement

Executor validation now independently enforces strict chronological order across every day in every batch. It also rejects a batch above the configured target unless it consists of exactly one explicitly flagged oversized publication day. These checks are independent of the batch digest: a caller cannot legitimize reordered dates merely by recalculating the hash. A synthetic regression test deliberately reverses days and recalculates the batch digest and ID; the chronological invariant must still reject it.


Additional negative tests recalculate batch hashes after changing the target size to prove that a multi-day batch exceeding the target is rejected independently of its digest, and reverse batch order to verify chronological enforcement across batch boundaries.


### Synthetic end-to-end pipeline coverage

Added `tests/test_justice_bulk_pipeline_integration.py` to exercise the planner, sequential executor, daily downloader, checkpoint writer, and raw archive together using deterministic in-memory HTTP responses. Scenarios cover multiple batches and pages, terminal empty pages, raw manifest/checkpoint creation, declared-count mismatch quarantine status, interruption and resume without refetching an already archived page, and detection of a modified archived body. These are synthetic offline tests only: they do not call the live Justice API, create canonical decision records, or grant legal reuse rights. They have been committed but not executed in this environment.


### 500,000-declaration planning-scale regression

A synthetic planning test constructs 1,000 consecutive publication days with 500 declared rows each and a 5,000-row target. It verifies a deterministic 100-batch plan totaling 500,000 declared source rows, with ten complete days per batch. This validates planner-scale arithmetic and deterministic grouping only; it does not fetch or prove the existence of 500,000 decisions.

The same 500,000-declaration synthetic plan is also passed through the executor's independent plan validator. This checks that the planner output and executor contract agree at the target scale without triggering network requests or archive writes.
