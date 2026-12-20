# GLOBAL JURISDICTION META — GLOBAL ARCHITECTURE

**Module:** `GLOBAL_JURISDICTION_INTELLIGENCE_X`  
**Schema:** `1.0.0`  
**Target branch:** `feature/asia-world-core-x`  
**Status:** architecture specification; implementation and source coverage are not yet verified.

## 1. Mission and scope

Build a jurisdiction-aware, temporal, provenance-preserving legal information infrastructure for sovereign states, dependent territories, autonomous regions, federal units and supranational legal orders.

The system must be capable of managing millions of source records and legal-document versions. Capacity is a design target, not a claim that those records have already been collected. Never synthesize missing legal texts, court decisions, audio recordings or official metadata.

The system covers:
- jurisdiction identity, status, boundaries and administrative hierarchy;
- constitutions and constitutional amendments;
- statutes, regulations, decrees, gazettes and local acts;
- original promulgated texts and every source-available consolidated or temporal version;
- amendments, repeals, transitional provisions and commencement rules;
- courts, decisions, opinions, judgments and case-law relationships;
- treaties, international law and supranational law;
- official source registries, open-data feeds and permitted APIs;
- audio/video records only where an official source publishes them and reuse/access conditions permit;
- legal-language metadata, translations and translation provenance;
- source verification, temporal verification, audit, retention and recovery.

## 2. Core design principles

1. **Source before assertion:** every legal claim and record must have a traceable source.
2. **No fabricated completeness:** missing records and unknown dates remain explicitly unknown.
3. **Immutable originals:** preserve original payloads and hashes; normalization creates a separate representation.
4. **Temporal precision:** distinguish adoption, promulgation, publication, entry into force, applicability and repeal.
5. **Jurisdiction hierarchy:** a country, territory, federal unit and municipality are distinct entities with explicit relationships.
6. **Separation of status:** ingestion, parsing, source verification, content verification and legal verification are separate states.
7. **No legal decision automation:** software may retrieve and explain evidence, but must not silently decide legal rights or replace qualified legal review.
8. **Local-first core:** ingestion and indexing must work locally; no mandatory cloud, billing, external AI or GitHub Actions dependency.
9. **Least privilege:** credentials stay outside the repository in a local secret store or environment configuration.
10. **Reproducibility:** every transformation records parser, schema and connector versions.

## 3. Global module map

| ID | Module | Responsibility |
|---|---|---|
| JUR-001 | Jurisdiction Identity Registry | Stable IDs, names, ISO references, status |
| JUR-002 | Territorial Hierarchy | Parent-child jurisdiction and boundary history |
| JUR-003 | Legal System Classifier | Evidence-based legal tradition and institutions |
| JUR-004 | Constitutional Registry | Constitutions and constitutional change |
| JUR-005 | Legislative Registry | Acts and subordinate instruments |
| JUR-006 | Official Gazette Registry | Official publication channels |
| JUR-007 | Source Connector Framework | API, open-data and controlled web adapters |
| JUR-008 | Raw Source Archive | Immutable source payloads |
| JUR-009 | Legal Document Normalizer | Canonical document representation |
| JUR-010 | Temporal Version Engine | Time-valid texts and applicable versions |
| JUR-011 | Amendment Graph | Amendment-to-provision relationships |
| JUR-012 | Repeal & Transition Engine | Repeal, savings and transitional rules |
| JUR-013 | Court Registry | Court hierarchy and jurisdiction |
| JUR-014 | Case Law Registry | Decisions, opinions and metadata |
| JUR-015 | Case Law Link Engine | Decision-to-provision and decision-to-decision links |
| JUR-016 | Treaty Registry | Bilateral, multilateral and international instruments |
| JUR-017 | Supranational Law Engine | EU and other supranational legal relationships |
| JUR-018 | Regional & Local Law Engine | Subnational and local legislation |
| JUR-019 | Legal Language Registry | Original language, translations and language status |
| JUR-020 | Audio/Video Evidence Registry | Official recordings and transcripts where available |
| JUR-021 | Citation Verification | Citation existence, precision, temporal fit and support |
| JUR-022 | Duty & Deadline Engine | Evidence-backed obligations and deadline rules |
| JUR-023 | Change Monitor | Source change detection and update queue |
| JUR-024 | Coverage Validator | Evidence-based completeness measurement |
| JUR-025 | Security & Access Control | Permissions, secrets and isolation |
| JUR-026 | Audit & Provenance | Append-only audit and chain of custody |
| JUR-027 | Checkpoint Engine | Durable batch checkpoints |
| JUR-028 | Recovery & Reconciliation | Restart, replay and integrity repair |
| JUR-029 | Quality & Regression Tests | Fixtures, schema and temporal tests |
| JUR-030 | Jurisdiction API | Search and controlled data access |

## 4. Canonical jurisdiction record

```yaml
record_type: jurisdiction
schema_version: "1.0.0"
jurisdiction_id: required_stable_id
names:
  official: []
  short: []
  historical: []
classification:
  kind: sovereign_state | dependent_territory | autonomous_region | federal_unit | local_authority | supranational
  sovereign_state: null
  parent_jurisdiction_id: null
  legal_system_id: null
identifiers:
  iso_3166_1_alpha2: null
  iso_3166_1_alpha3: null
  iso_3166_2: null
  source_native_ids: []
temporal:
  valid_from: null
  valid_until: null
sources: []
verification:
  identity: unverified
  status: unverified
  boundaries: unverified
audit:
  created_at: required
  updated_at: required
  record_hash: required
```

ISO identifiers are references, not proof of sovereignty or legal coverage. Historical and disputed statuses require source-backed records and human review.

## 5. Canonical legal document and version records

A legal act and each of its versions are separate entities.

```yaml
record_type: legal_act
schema_version: "1.0.0"
legal_act_id: required_stable_id
jurisdiction_id: required
official_title: required
act_number: null
act_type: required
issuing_authority: null
publication:
  gazette_id: null
  publication_date: null
  publication_reference: null
source_refs: []
relations:
  amends: []
  amended_by: []
  repeals: []
  implements: []
  treaty_basis: []
verification:
  source: unverified
  metadata: unverified
  content: unverified
  legal_relations: unverified
```

```yaml
record_type: legal_text_version
version_id: required_stable_id
legal_act_id: required
version_kind: original | consolidated | temporal | corrected | translation
language: required
text_uri: required
source_document_hash: required
temporal:
  adopted_at: null
  promulgated_at: null
  published_at: null
  valid_from: null
  valid_until: null
  effective_from: null
  effective_until: null
  applicability_from: null
  applicability_until: null
provenance:
  source_id: required
  retrieved_at: required
  connector_version: required
  parser_version: required
verification:
  source_verified: false
  content_verified: false
  temporal_verified: false
  completeness_verified: false
```

Do not collapse publication, validity, effectiveness and applicability into a single date. Overlapping or complex temporal effects must be represented explicitly and sent for review rather than silently rejected or guessed.

## 6. Source connector contract

Each source adapter declares:
- `source_id`, publisher, official status and jurisdiction scope;
- canonical base URL and permitted endpoints;
- access method: API, open-data package, downloadable publication or controlled manual intake;
- authentication requirements without storing secrets in source code;
- terms, licence, redistribution and retention restrictions;
- coverage period, document types, known omissions and update frequency;
- rate limits, pagination and retry policy;
- last successful check, connector version and schema version.

Every retrieval stores retrieval timestamp, HTTP status where applicable, content type, ETag/Last-Modified where available, source-native identifier, exact source URL and SHA-256. A changed payload creates a new immutable observation. A matching hash does not by itself prove legal equivalence.

## 7. Audio and audiovisual records

Audio/video is a separate evidence class, not a substitute for the official written legal text.

```yaml
record_type: legal_media_record
media_id: required_stable_id
jurisdiction_id: required
related_document_ids: []
related_case_ids: []
media_kind: audio | video | broadcast | hearing_recording | official_reading | other
publisher: required
source_url: required
published_at: null
recorded_at: null
language: null
duration_seconds: null
media_hash: required
transcript:
  transcript_id: null
  transcript_source: official | human | machine | unavailable
  transcript_hash: null
  reviewed: false
rights:
  access_status: unknown
  reuse_status: unknown
  licence_reference: null
verification:
  publisher_verified: false
  media_integrity_verified: false
  transcript_verified: false
```

Only ingest recordings that are lawfully accessible under source terms and applicable rights. Preserve the original media where permitted; otherwise store a source reference and integrity metadata. Machine transcripts must be labelled as machine-generated until reviewed. Never represent a transcript as an official verbatim record without evidence.

## 8. Court decision and case-law relationship

Decision records must separate court identity, case number, decision date, publication date, procedural status, text versions and source. Provision links must include:
- decision ID and legal act/version/provision IDs;
- relationship type (application, interpretation, historical reference, distinguishing, confirming, overruling, constitutional review);
- exact evidence excerpt and text offsets;
- decision date and version of law considered;
- extraction method, confidence and reviewer;
- independent source, content, link and temporal verification statuses.

A citation or detected phrase alone is not proof that a court adopted a legal proposition.

## 9. Million-record storage and indexing

The architecture must scale horizontally in logical partitions without requiring cloud services:
- partition by jurisdiction and record family;
- immutable raw-object store with content-addressed hashes;
- relational metadata index for IDs, dates, status and relationships;
- full-text index as a rebuildable derivative;
- optional graph index for amendments and case-law links;
- media stored separately from metadata and transcripts;
- deterministic pagination and resumable import cursors;
- retention and deletion rules that respect legal rights and source licences.

Do not store one million copies of the same text. Deduplicate identical payload bytes by hash while preserving each source observation, publication event and legal version as distinct metadata records.

## 10. 1,000-record checkpoint protocol

Count only unique, durably committed records. Failed, rejected and duplicate records are tracked separately and do not advance the successful-record threshold.

```yaml
record_type: jurisdiction_checkpoint
checkpoint_id: required
scope: global | jurisdiction | module
threshold: 1000
first_record_id: required
last_record_id: required
committed_unique_records: 1000
failed_records: 0
rejected_records: 0
duplicate_observations: 0
pending_records: 0
schema_version: required
connector_versions: []
previous_checkpoint_hash: null
checkpoint_hash: required
created_at: required
verification_status: pending
```

Checkpoint creation must be transactional and idempotent. Persist the counter and checkpoint event in the same transaction or use a recoverable outbox. On restart, reconcile from committed record IDs, not an in-memory counter. Maintain both per-jurisdiction checkpoints and a global checkpoint; never double-count one record in the global total.

## 11. Coverage and completion scoring

Report independent measures:
- identity coverage;
- source discovery and source verification;
- current legislation coverage;
- original-text coverage;
- temporal-version coverage;
- amendment/repeal coverage;
- court and case-law coverage;
- territorial/local coverage;
- media-record coverage;
- translation coverage;
- test and verification coverage.

Every percentage must name its denominator and evidence source. A jurisdiction cannot be 100% complete unless its defined scope, known source coverage, historical boundaries, exclusions and verification evidence are documented. Unknown source coverage must remain unknown, not be converted into a guessed percentage.

## 12. Security, privacy and operational safeguards

- No API keys, passwords, private tokens or personal data in Git.
- No arbitrary code execution from imported documents.
- Treat every source payload as untrusted input.
- Sanitize parsers and isolate media processing.
- Respect copyright, database rights, privacy, court anonymization and access restrictions.
- Keep a local audit trail and verify backups through restore tests.
- No automatic legal advice, legal filing, payment or external publication.
- No GitHub Actions requirement; local test commands and fixtures are the baseline.

## 13. Local test matrix

Minimum test groups:
1. jurisdiction identity and hierarchy;
2. schema validation and unknown-value preservation;
3. immutable raw payload and hash verification;
4. idempotent ingestion and duplicate observation handling;
5. temporal boundaries and overlapping-effect review;
6. amendment graph integrity;
7. repeal and transitional provisions;
8. court hierarchy and historical court identity;
9. decision-to-provision evidence links;
10. audio/video rights and transcript provenance;
11. checkpoint exactly at 1,000 unique commits;
12. crash between commit and checkpoint recovery;
13. replay without double counting;
14. source schema drift quarantine;
15. secret redaction and untrusted document handling;
16. backup and restore integrity.

Network access is not required for unit tests. Use fixed, legally reusable fixtures and mocked source responses. Live-source checks are optional manual integration tests.

## 14. Delivery stages

- Stage A: schemas, IDs, validation and source registry.
- Stage B: raw archive, connector contract and local fixture importer.
- Stage C: temporal versioning, amendment graph and repeal handling.
- Stage D: courts, decisions and evidence-based legal links.
- Stage E: territory, treaty, supranational and local-law coverage.
- Stage F: media evidence, transcript provenance and language support.
- Stage G: million-record load tests, checkpoint recovery and indexes.
- Stage H: per-jurisdiction coverage audit and production readiness review.

No stage is complete until code exists, tests have actually run, and evidence is recorded. This document alone does not establish implementation, legal completeness or certification.
