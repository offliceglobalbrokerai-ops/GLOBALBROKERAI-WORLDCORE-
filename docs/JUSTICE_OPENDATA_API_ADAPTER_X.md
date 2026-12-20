# Justice Open Data API Adapter X

## Confirmed API structure
The Ministry of Justice documents a public REST API for anonymized decisions:
1. GET https://rozhodnuti.justice.cz/api/opendata — years.
2. GET /{year} — months for a year.
3. GET /{year}/{month} — days for a month.
4. GET /{year}/{month}/{day} — decisions published on that day, paginated with page starting at 0; official documentation states 100 decisions per page.
5. The daily listing supplies basic decision data and a detail link for each decision.

Official documentation: https://rozhodnuti.justice.cz/opendata/

## Implemented client primitives
- URL builders for the documented calendar hierarchy and daily page parameter.
- Injectable JSON transport; no network access at import time.
- Conservative page extraction supporting a top-level list or common list envelopes.
- Fail-closed handling for unknown payload shapes.
- Iteration stops at the first empty page and raises if the configured page cap is reached.
- Detail URLs are returned as untrusted data; callers must validate host and scheme before fetching.

## Deliberate limitations
- Calendar traversal, detail fetching and production schema mapping are not implemented.
- No undocumented detail endpoint shape is assumed.
- The API is not claimed to cover Supreme Court, NSS or Constitutional Court collections.
- No licence for redistribution or AI training is inferred.
- No records are imported into the production corpus.

## Test command
python -m pytest tests/test_justice_opendata_client.py -q

## Current status
- Client code and synthetic tests: committed.
- Test execution in this GitHub operation: not performed.
- Real decision records fetched/imported: 0.
- Production API integration: incomplete.
- GitHub Actions: not used.


## Live API observation (20 December 2026)
The root catalogue was queried directly at `https://rozhodnuti.justice.cz/api/opendata`.
Its observed JSON rows use the Czech keys `rok`, `pocet`, and `odkaz`.
The seven rows returned declared counts for 2020–2026 totalling 622,514.
This is a sum of source-declared publication counts, not a verified count of unique decisions.
The root response is a live observation and must be snapshotted with retrieval time and hash by a production collector.

## Additional implemented safeguards
- Strict catalogue row validation with configurable source field names.
- Source-declared count aggregation clearly distinguished from unique record counts.
- API URI validation restricted to HTTPS on the official host and API path.
- Tests include the observed Czech catalogue field names and malicious URI rejection.

## Remaining work
The nested year/month/day response envelopes and detail URI shape must be fetched and inspected before an automated crawler is implemented. No guessed fields or unverified links are followed.


## Follow-up validation hardening
- Catalogue links are now validated before they are accepted: HTTPS, exact official hostname, and exact API path boundary.
- Boolean values are rejected where an integer count is required.
- The catalogue tests explicitly import the functions under test and include hostile-host/path cases.
- These changes are committed, but the test suite has not been executed in this operation.


## Daily decision record mapping (provisional)
A separate mapper now translates the daily-list fields described in the public API material into a source-preserving intermediate record:
- `soud` → `court_name_original`
- `jednaciCislo` → `source_identifier_raw` only; its classification as spisová značka versus číslo jednací remains unverified
- `autor` → `author_as_published` without assigning a judicial role
- `ecli` → `ecli`, when present
- `datumVydani` / `datumZverejneni` → decision/publication dates
- `predmetRizeni`, `klicovaSlova`, `zminenaUstanoveni` → source-preserving subject, keywords and provisions
- `odkaz` → untrusted `detail_uri_candidate`; it is not fetched by this mapper

The mapping intentionally leaves decision type and judicial role unknown, does not establish a case identity, and does not claim that a docket number is a separate file number. It is an intermediate object, not yet a canonical decision record.

The field details above are documented in a community-maintained OpenAPI specification in the MSPotevrenadata GitHub organization. The official portal confirms the calendar hierarchy and that daily entries provide basic data plus a detail link, but it does not publish the detail endpoint contract. Therefore the example `/api/finaldoc/{id}` path remains unverified and is not followed by this adapter.

New files:
- `worldcore/justice_daily_record.py`
- `tests/test_justice_daily_record.py`

No live decision details were fetched or imported. Tests are authored but not executed in this GitHub operation.


## Calendar traversal implementation
The client now parses the observed year (`rok`), month (`mesic`) and day (`datum`) catalogues and traverses the documented year → month → day hierarchy through an injected read-only JSON transport. Each source link is checked against the exact official HTTPS host and API path. Day entries are checked against their parent year/month.

The traversal yields publication-day metadata and source-declared counts only. The audit runner requests daily decision pages and can persist exact response snapshots with retrieval receipts. Detail fetching, a defined throttling policy, and durable normalized decision-record import remain outstanding.


## Daily-page dry-run accounting
A new worldcore/justice_ingest_batch.py module provides a deterministic, storage-free batch processor for daily-page records. It computes canonical SHA-256 fingerprints, maps supported metadata, counts exact duplicates, and quarantines invalid rows with a reason.

Every batch reports expected, retrieved, imported, duplicates, rejected, quarantined and verified counters. The verified count deliberately remains zero until source-document verification is implemented.

The processor explicitly reports batch_status=dry_run and persistence_performed=false. A successful mapping is not legal/source verification and is not an import into the durable corpus.

Also fixed a missing datetime.date import in the calendar parser and tightened integer coordinate validation so booleans are not accepted as years, months, days, page numbers or page limits.


## Paginated day batch integration
The dry-run processor now accepts the page tuples yielded by the existing day-page iterator. It verifies contiguous page numbering, records a SHA-256 fingerprint and record count for each raw page payload, and combines all page records into the same deduplication/quarantine counters. This helper remains in-memory only; the separate audit runner is responsible for fetching and optionally persisting page payloads.


## Bounded HTTPS JSON transport
Added `worldcore/justice_http_transport.py` with:
- HTTPS and exact-host/API-path validation before requests;
- redirects restricted to the same official API namespace;
- finite request timeout and response byte cap;
- JSON content-type and UTF-8 JSON validation;
- bounded retries with exponential backoff for transient network failures and selected HTTP statuses;
- explicit User-Agent and GET-only requests.

The transport is injectable for offline tests. Tests use synthetic responses and do not call the live service. The transport does not itself persist responses or claim source verification; the audit runner owns durable raw snapshots and retrieval receipts.


## Identifier mapping correction — 20 December 2026

The intermediate daily-record mapper now preserves `jednaciCislo` only as
`source_identifier_raw`, with the original field name, the published schema
label (`Spisová značka`), and
`identifier_classification_status=unverified`. It no longer assigns this
value to `docket_number_raw`. The canonical spisová značka / číslo jednací
classification remains blocked pending raw live list + detail + official UI
comparison. The source value is not parsed or normalized.


## Pagination integrity guard — 20 December 2026

The local audit runner fingerprints each decoded page payload while
traversing a publication day. If a page payload repeats, the run fails closed.
The configured page cap is validated before requests. A successfully exhausted
day reports `pagination_integrity_status=passed_no_repeated_page_payloads`.

This guard does not prove that the source omitted no records, that distinct
payloads contain distinct decisions, or that the declared daily count is
correct. Exact response bodies can now be persisted through the optional raw
archive integration described below.


## Exact raw-response archive — 20 December 2026

Added `worldcore/justice_raw_archive.py` for local persistence of exact
HTTP response bytes. Each archived object receives a SHA-256-addressed body
file and a JSON sidecar containing request/final URI, HTTP status, content
type, ETag, Last-Modified, retrieval time, captured response headers, byte
length and SHA-256. Files are created without overwriting existing archive
objects; unsafe batch/item identifiers are rejected. The transport now
retains the response headers needed by the sidecar.

The audit runner is now wired to this persistence layer through the optional
`raw_archive_dir` argument and CLI option `--raw-archive-dir`. When enabled,
it persists year/month/day catalogue responses and every daily decision page,
including the terminal empty page, and includes archive paths and persistence
counts in receipts and the run summary. Without this option, the previous
metadata-only behavior remains available.

This is a local archival capability only. It does not imply that any response
has been fetched from the live service, that records are verified decisions,
or that redistribution/training reuse is permitted.


## Resumable raw archive hardening — 20 December 2026

The raw archive now supports safe reruns for a caller-supplied stable batch ID:
`--batch-id` or `run_audit(batch_id=...)`. Existing body/manifest pairs are
accepted only when the stored body length and SHA-256 match and the manifest
references the same digest, byte count and filename. A mismatch or tampered
body fails closed. This is object-level verified resume: the runner refetches
source responses and verifies that the bytes match the existing archive; it
does not resume a network stream at an arbitrary byte offset.

The daily summary now marks `raw_page_payloads_persisted` true only when the
raw archive option is enabled. The top-level summary includes the raw archive
item count. A stable batch ID is required to reuse the same archive namespace.

## Live root catalogue observation — 20 December 2026

The official root API was reachable during research and returned seven year
rows (2020–2026). Their source-declared counts sum to 622,514. This is a
current catalogue count observation, not a local raw snapshot, not a count
of verified unique decisions, and not proof that every row can be retrieved.
The official documentation describes the database as anonymized decisions
from district, regional and high courts; separate official links are provided
for the Supreme Court, Supreme Administrative Court and Constitutional Court.


## Public decision-page link validation — 20 December 2026

Added `worldcore/justice_detail_link.py` to validate the observed public UI
route `https://rozhodnuti.justice.cz/rozhodnuti/?id=<UUID>`. The validator
requires HTTPS, the exact official host, the exact `/rozhodnuti/` path, and
exactly one UUID-valued `id` query parameter. It rejects foreign hosts,
lookalike hosts, credentials, fragments, malformed IDs and guessed API paths.

This route is evidenced by official decision-page URLs exposed by the portal.
It is a public HTML/UI route, not proof of an underlying detail JSON or PDF
endpoint. The adapter does not yet fetch decision detail content. A live daily
API record's `odkaz` must first be captured and compared with this route before
the field is promoted from candidate to verified detail URI. The existing
`/api/finaldoc/{id}` example remains unverified and is deliberately rejected.

Test: `tests/test_justice_detail_link.py` (synthetic URI validation only).



## Daily detail-link classification — 20 December 2026

The daily-record mapper now preserves the exact raw `odkaz` value and classifies
it separately. A value matching the observed public route
`/rozhodnuti/?id=<UUID>` is marked
`route_shape_validated_source_binding_unverified`; the UUID is exposed as
`source_detail_page_id`, but no claim is made that the page is bound to the
specific daily row until a live raw daily response and the corresponding page
are compared. Rejected values remain available in `detail_link_raw`, with a
validation error. Missing and non-text values are distinguished.

The mapper does not trim, rewrite, fetch, or promote the raw value. A validated
URI is only a public HTML/UI route candidate. It is not a JSON API or PDF URL,
and no detail fetch endpoint has been implemented. Official portal
documentation confirms that daily records include a link to detailed
information, while the public portal exposes decision pages with UUID IDs.
Sources: https://rozhodnuti.justice.cz/opendata/ and
https://rozhodnuti.justice.cz/rozhodnuti/?id=48aaa8f4-a7d9-4a23-816d-61dd6f2cf7d2

Tests are authored for route-shape classification, exact raw-value
preservation, rejected/missing/non-text values, and daily-record integration.
They have not been executed in this GitHub operation.


## Correction: daily API detail link route evidence — 20 December 2026

The community-maintained OpenAPI document in MSPotevrenadata shows a daily
record example whose `odkaz` is
`https://rozhodnuti.justice.cz/api/finaldoc/{UUID}`. This is stronger evidence
than the earlier assumption that every daily `odkaz` uses the public HTML
`/rozhodnuti/?id={UUID}` route. The OpenAPI document is not the Ministry's
official API contract, so the path is recorded only as
`community_openapi_example_route_shape_unverified`.

The mapper now distinguishes:
- `public_html_page`: observed HTML page route;
- `api_detail_candidate`: route shape shown in the community OpenAPI example,
  not yet verified by a live response;
- `unknown` / `rejected`: missing, malformed, or unsupported values.

The exact raw value remains in `detail_link_raw`. An API candidate is exposed
as `detail_endpoint_candidate`; it is not copied into
`detail_link_validated_uri`. The detail endpoint's response type, redirects,
content type, and PDF/HTML/JSON semantics remain unknown because a live request
could not be inspected in this research step. No detail fetcher is enabled.

Evidence:
- Official portal documents that each daily record has a detail-information
  link: https://rozhodnuti.justice.cz/opendata/
- Community OpenAPI example includes `/api/finaldoc/{UUID}`:
  https://github.com/MSPotevrenadata/soudnirozhonduti_api/blob/main/YAML_rozhodnuti.yaml
- A web retrieval attempt of the example endpoint did not return inspectable
  response content; therefore no live detail payload is claimed.


## Status reconciliation after route-evidence correction

This section supersedes earlier statements in this document that treated
`/api/finaldoc/{id}` only as an unsupported guess or assumed that the daily
`odkaz` must use the public HTML route. The route appears as an example in
the community-maintained OpenAPI specification, but has not been verified
against a live daily API payload and live detail response. It therefore
remains a candidate only. No claim is made that the endpoint returns JSON,
HTML, PDF, or a redirect. The implementation only classifies the exact
HTTPS host + route + UUID shape and rejects query strings and fragments.

## Daily mapper regression coverage — 20 December 2026

A regression assertion now checks that a valid UUID in the community
OpenAPI `/api/finaldoc/{UUID}` example is preserved by the daily-record
mapper as `api_detail_candidate`, with its UUID exposed as
`source_detail_page_id`. The candidate remains unverified and is not promoted
to `detail_link_validated_uri`. The public HTML route test now expects the
specific `public_html_route_shape_validated_source_binding_unverified`
status emitted by the current classifier.

These are synthetic regression tests. They do not establish that the candidate
endpoint is live, nor that any decision detail has been fetched.

## Raw detail probe: candidate only, not a verified API contract

The community OpenAPI example contains a `/api/finaldoc/{UUID}` link shape. The
route is not confirmed by the official API contract and its response media type
and redirect behavior remain unknown.

`worldcore/justice_detail_probe.py` therefore provides a separate, bounded
raw-byte probe. It accepts only HTTPS requests to the exact
`rozhodnuti.justice.cz/api/finaldoc/{UUID}` route, rejects query strings and
fragments, limits response bytes, and does not decode or assume JSON/PDF/HTML.
Redirects are accepted only if they resolve to the exact same finaldoc URI.
The response envelope records status, final URI, headers, retrieval time,
content type, byte count (derivable from the body), and SHA-256.

`persist_raw_detail_response` stores the exact response body with a
`.body` suffix and a JSON manifest. The manifest explicitly keeps
`detail_route_contract_verified=false` and `legal_reuse_approved=false`.
Non-200 responses may be captured as evidence; they must not be promoted to
decision records. This probe is not yet wired into bulk ingestion.

No live finaldoc response has been captured by this change. Unit tests were
added but have not been executed in this environment. A successful local test
run and a real HTTP capture are separate acceptance gates.


## Detail-probe safety hardening — 20 December 2026

The candidate finaldoc URI validator now evaluates the parsed hostname inside
its guarded authority-parsing block, so malformed bracketed authorities and
invalid ports fail with the domain-specific validation error rather than
leaking a raw parser exception. Synthetic cases cover malformed authorities,
invalid ports, and credential/host spoofing.

The raw detail archive now verifies the complete expected manifest metadata
when reusing an existing detail object, not only its byte digest and filename.
It records `detail_response_importable=false` and
`decision_record_promoted=false` for every captured detail response. This is
intentional: even an HTTP 200 response with a PDF content type is only raw
source evidence until route identity, source binding, and document semantics
are independently verified. Non-200 responses can also be retained as
negative evidence and are never importable decision records.

Tests now exercise a real NUL byte in binary payloads, malformed URI
validation, manifest tampering, and non-200 evidence capture. These tests are
committed but have not been executed. No live detail response has been
captured and no court decision has been imported.


## Decision identity verification gate — 20 December 2026

Added `worldcore/justice_identity_verification.py` and its synthetic tests.
The verifier binds the daily source row to its canonical JSON SHA-256, extracts
the UUID only from the accepted finaldoc URI shape, compares requested and
final response URIs with the exact source `odkaz`, verifies the raw response
body digest, and requires independently extracted detail metadata for exact
court name, source identifier, decision date, and a supported decision type.

The verifier does not parse document bytes. A future PDF/HTML/JSON parser must
supply the extracted detail metadata; until then the normal result is
`blocked_pending_identity_evidence`. Any missing or mismatching identity field,
non-200 response, URI mismatch, or unsupported decision type blocks canonical
promotion. The original source identifier remains unclassified as between
spisová značka and číslo jednací. A successful identity check only marks the
record ready for a separate canonical mapping gate; it does not grant legal
reuse or AI-training rights.

Synthetic tests cover blocked missing evidence, exact matching metadata,
court/identifier/date mismatches, unsupported decision type, HTTP failure,
source/detail URI mismatch, and invalid daily records. Tests are committed but
have not been executed. No live detail response or decision record has been
captured or imported.


### Identifier classification remains a separate gate

A follow-up hardening separates identity matching from canonical promotion.
The detail parser must explicitly classify the source identifier as either
`spisova_znacka` or `cislo_jednaci`; an exact string match alone does not
establish the identifier's legal/administrative meaning. The verifier may mark
the canonical-mapping gate as passed, but `canonical_record_promotion_allowed`
remains false until a separate canonical schema and provenance gate accepts
the record. This prevents a provisional daily field label from being silently
treated as authoritative classification.


### Extraction provenance binding

The identity gate additionally requires extraction status, parser identifier,
parser version, and `extraction_source_body_sha256`. The latter must equal the
SHA-256 of the exact archived detail bytes. Partial extraction, missing parser
identity, or a hash from another document blocks the mapping gate. This records
which parser/version produced the supplied metadata and binds that metadata to
the captured object; it does not independently prove that the parser is correct.


### Identity-gate regression hardening

The identity verifier now maps each missing extracted field to its corresponding
named check instead of leaving that check in a misleading `pending` state.
Missing parser ID or version is reported through the shared
`detail_extractor_identity` check. Partial extraction is explicitly reported
as `incomplete` and blocks the mapping gate.

The gate also requires a non-empty response media type other than
`text/html`. This is a conservative rejection of missing media metadata and
HTML error/login pages; it is not a declaration that the finaldoc endpoint's
official media type is known. The finaldoc route and its media contract remain
unverified. A valid media type plus HTTP 200 is still insufficient without
exact-byte SHA-256 integrity and independently supplied parser provenance.

New synthetic regression cases cover every required metadata field being
missing, a corrupted raw-body digest, and HTML/missing content type. The
existing partial-extraction assertion now expects `incomplete`.

GitHub writes were read back and their blob SHAs verified. Tests have not been
run locally; no GitHub Actions were used. No live detail response was fetched,
and no court decision was downloaded or imported by this change.


## Canonical court-decision record schema v2

Added `schemas/court_decision_record_v2.schema.json` as a stricter, evidence-
preserving schema for future canonical candidates. It separates jurisdiction,
time-versioned court identity, source identity, decision metadata, provenance,
procedural links, verification gates, and legal/rights status.

The source identifier is stored in its original form together with the exact
source field and declared label. Its classification is a separate nullable
field with an explicit status. The schema keeps `case_file_number` and
`docket_number` separate and conditionally requires the corresponding
canonical field only when classification is reviewed or verified. Unclassified
source values must remain raw; they must not be copied into either canonical
number field by assumption.

Procedural relations require a target decision ID and an evidence status.
Court identity supports version validity dates and predecessor/successor IDs.
Provenance binds source URI, retrieval time, source fingerprint, detail-body
hash, extractor identity/version and extraction status. Rights separately track
access, reuse, redistribution, AI-training permission and privacy review.

Schema validation is only a structural check. It does not prove that the
source is authentic, that extraction is correct, that a procedural link is
true, or that legal reuse is permitted. Promotion remains a separate explicit
gate; all rights default to unknown unless supported by evidence.

The new JSON schema was fetched back from the target branch and parsed as
valid JSON. No runtime schema-validation test has yet been run. No real court
decision was imported or promoted.


## Runtime schema validator v2

Added `worldcore/court_decision_schema_validator.py` and
`tests/test_court_decision_schema_validator.py`. The runtime validator uses
JSON Schema Draft 2020-12 and the project now declares
`jsonschema>=4.21,<5`.

The validator checks the candidate against the repository's v2 schema and
returns structured validation errors with JSON-style paths. Missing schema or
invalid schema definitions raise an explicit schema error. Malformed input
objects fail closed.

Identifier constraints were tightened: a raw identifier classified as
unverified, machine-classified, unknown or disputed cannot be copied into
either canonical number field. A reviewed/verified classification requires
the matching canonical field to be a non-empty string. The other identifier
field remains distinct.

The validator always returns `promotion_allowed=false`. It also rejects a
candidate that asserts `promotion_status=approved`; an independent
authorization workflow must be designed and evidenced before any promotion.
Structural validation is not source verification, parser validation, legal
review, or permission to reuse data.

Tests have been added for minimal valid structure, missing sections, invalid
hashes, unsupported identifier promotion, reviewed identifier mapping,
procedural-link completeness, malformed payloads and unauthorized approval.
These tests have not been executed in this GitHub-only change. The schema and
validator files were read back from the target branch; no GitHub Actions were
used and no real decision was imported.


## Source-bound raw detail archive receipt — 20 December 2026

The raw detail archive accepts an optional original daily API record. When
provided, it maps the record without rewriting its raw values, validates the
candidate `/api/finaldoc/{UUID}` URI, requires exact equality between the
daily-record URI and both the requested and final response URI, and requires
the archive item ID to equal that source UUID.

The immutable detail manifest then records the canonical JSON SHA-256
fingerprint of the original daily record, source UUID and URI, and the daily
court name, raw source identifier and decision date as mapped source metadata.
An existing archive pair is accepted on resume only if the complete expected
manifest matches; altered source binding metadata is therefore rejected.

This is an evidence-linking control, not proof that the finaldoc endpoint is an
officially supported API contract, not a document parser, and not a canonical
decision import. The manifest continues to mark route contract verification,
source verification, decision promotion and legal reuse as false. If no daily
record is supplied, the legacy unbound evidence-capture behavior remains
available and is explicitly labelled `not_supplied`.

Synthetic tests were authored for exact source binding, URI mismatch and
archive item-ID mismatch. They have not been executed in this GitHub operation.


## Conservative identity candidate extractor — 20 December 2026

Added `worldcore.justice_identity_candidate_extractor`. It accepts parser-produced
text plus the exact raw document bytes, media type and parser identity. It binds
the output to SHA-256 of the raw bytes and separately fingerprints the extracted
text. It does not itself parse PDF, HTML or JSON binary/source content; that
remains the responsibility of a format-specific parser adapter.

The extractor recognizes only explicitly labelled court name, decision date,
`Spisová značka`, `Číslo jednací`, and a single explicit decision-type heading.
Each field retains source-text character offsets. Missing, invalid or multiple
conflicting values are marked and quarantined. Case-file number and docket
number remain separate fields; when both labels occur, identifier
classification is ambiguous and the candidate is quarantined.

Even a `candidate_complete` result is not a verified identity: source
identifier classification remains `unverified`, canonical promotion remains
false, and legal reuse remains false. The new synthetic test file covers
explicit labels, identifier separation, conflicting labels, missing/ambiguous
fields, invalid dates, unsupported inputs, size limits and ambiguous decision
types. Tests and Ruff have not been executed in this operation.


## Candidate extraction → identity verification adapter — 20 December 2026

The candidate extractor now exposes `build_identity_verification_metadata()`.
It maps only explicitly labelled candidate fields into the verifier's input
contract, preserving the distinction between `case_file_number` and
`docket_number`. It binds the extraction to the raw response SHA-256 and
carries the parser ID/version. Incomplete or quarantined candidates are passed
with `extraction_status=quarantined`; they cannot satisfy the verifier gate.

Two integration tests were added to the existing identity-verification test
file: one exercises a fully labelled synthetic decision through extraction,
adaptation and verification; the other proves an incomplete candidate remains
blocked. Even a matching result only reaches the next canonical-mapping review
gate. `canonical_record_promotion_allowed` remains false and
`legal_reuse_approved` remains false.

No PDF/HTML/JSON byte parser is included by this adapter. No live source records
were fetched. Tests and Ruff have not been executed in this operation.


## Quarantine and review ledger — 20 December 2026

Added `worldcore.justice_quarantine` and
`tests/test_justice_quarantine.py`. Quarantine records use a deterministic
content-addressed ID over source body/source-row fingerprints, parser identity,
reasons, evidence references, explicit observation timestamp and structured
details. The timestamp is an input, not an internally generated wall-clock
value, so identical evidence and inputs produce the same ID.

Duplicate signals remain separate: exact document-body SHA-256 and exact
source-record fingerprint. A shared case-file number or docket number is not
a duplicate criterion and does not merge documents.

Retry scheduling is explicit and bounded (maximum 10 attempts per configured
policy, default 3); retry delay is bounded. Retry completion requires a prior
scheduled retry. Audit events are deterministic, content-addressed and
appended to a local JSONL ledger. Identical event IDs are idempotent; malformed
ledger lines and conflicting content are rejected. The API does not rewrite
existing ledger lines. The ledger belongs in the local archive/runtime data
area, not in Git with raw court documents.

Supported events are `quarantined`, `retry_scheduled`, `retry_completed`,
and `released_for_review`. There is deliberately no `promoted` event.
Both quarantine records and audit events enforce
`canonical_record_promotion_allowed=false` and
`legal_reuse_approved=false`; release for review means human review only.

Synthetic tests cover deterministic IDs, changed evidence, separate duplicate
signals, same case number with different document bytes, malformed evidence,
retry limits, append idempotency, ledger tampering, forged event IDs and the
non-promotion review gate. These tests and Ruff have not been executed in this
GitHub-only operation. No live court data was fetched or imported.


## Daily source → detail identity → quarantine orchestration — 20 December 2026

Added `worldcore.justice_identity_pipeline.evaluate_daily_decision_detail()`
with synthetic end-to-end tests in
`tests/test_justice_identity_pipeline.py`. The orchestrator accepts one
already captured daily source object, one bounded raw detail response,
parser-produced text, explicit parser identity/version and an explicit
observation timestamp. It then runs candidate extraction, adapts the fields
for identity verification, compares source/detail identity, checks duplicate
signals against the supplied quarantine-record set and creates a quarantine
record on any failure.

The function performs no network request and no persistence. The caller must
first preserve the exact response through the raw archive and supply the
resulting response object; the orchestrator itself does not prove that the
response was archived. Parser-produced text is not independently validated
as a faithful rendering of the raw bytes: that remains a responsibility of a
format-specific parser and its tests.

A complete matching assessment is labelled
`identity_ready_for_human_review`, not imported or promoted. Duplicate
checking currently covers only the existing quarantine records explicitly
passed by the caller; it is not a global index over all archived documents or
the full decision corpus. Both promotion and legal reuse remain false.

Synthetic tests cover a complete evidence path, incomplete extraction,
daily/detail URI mismatch, non-200 response, exact-body duplicate and distinct
body bytes with the same case identifier. Tests and Ruff have not been
executed; no live source record has been fetched or imported.


## Strict JSON detail parser — 20 December 2026

Added `worldcore.justice_json_parser.parse_justice_json_document()` and
synthetic tests. The parser accepts only `application/json` and
`application/*+json`, strict UTF-8, bounded bytes, bounded nesting and node
counts, duplicate-key rejection, and rejection of non-standard numeric
constants and malformed/trailing JSON.

It requires an explicit caller-supplied JSON Pointer map for each requested
candidate field. It does not recursively search unknown response objects or
assume an undocumented finaldoc response shape. Only non-empty text values
are accepted. Decision types are limited to an explicit allowlist. Output
contains labelled candidate text, exact JSON Pointer evidence, and SHA-256
of the original raw bytes. It does not alter or replace the raw archive.

This parser is not connected to a live detail endpoint. No official JSON
detail contract or field map has been verified, so no production field map
is supplied. Its output must still pass the existing candidate extractor and
identity verifier; matching evidence only reaches human review. Canonical
promotion and legal reuse remain false.

Synthetic tests were authored but not executed in this GitHub-only operation.
No live decision details were fetched or imported. No GitHub Actions were used.


## Bounded HTML detail parser — 20 December 2026

Added `worldcore.justice_html_parser.parse_justice_html_document()` using
Python's standard-library `html.parser.HTMLParser`. It accepts only
`text/html`, strict UTF-8, and bounded byte, nesting, node and extracted-text
sizes. It discards script, style, template, iframe, SVG and other non-content
elements, plus elements marked hidden, aria-hidden, or hidden by simple inline
CSS. It executes no active content and fetches no external resources.

The parser returns normalized visible text, SHA-256 of both the exact raw
bytes and extracted text, and explicit non-execution flags. It does not infer
court fields or legal meaning. The downstream candidate extractor remains
responsible for recognizing explicitly labelled lines and binding them to the
same raw body hash. HTML character offsets refer to normalized extracted text,
not byte offsets in the original markup.

Synthetic tests cover active/hidden content removal, HTML entities, malformed
markup tolerance, invalid encodings, limits and integration with the existing
candidate extractor. Tests and Ruff have not been executed in this GitHub-only
operation.

The official Justice Open Data portal still does not establish that the
candidate finaldoc route returns HTML. This parser is a format adapter only;
no live endpoint contract or production HTML field map is claimed. No live
court decision was fetched or imported. Canonical promotion and legal reuse
remain false. No GitHub Actions were used.


### Parser-to-identity pipeline boundary

Additional synthetic integration cases exercise the JSON parser through the
existing daily-source/detail identity orchestrator. A matching JSON fixture
can reach `identity_ready_for_human_review` only; it is not promoted or
approved for reuse.

The HTML parser is also exercised through the orchestrator, but the current
identity verifier deliberately rejects `text/html` detail media as an
unsupported/potential error or login page. Therefore an HTML-derived candidate
is quarantined by the present end-to-end gate. This is intentional fail-closed
behavior until the official detail response contract and a reliable HTML
document-type/authenticity check are established. The HTML parser's standalone
text extraction does not override that identity gate.

Both cases are synthetic tests, not evidence that the official detail route
returns either JSON or HTML. They have been committed but not executed.


## PDF container preflight — 20 December 2026

Added `worldcore.justice_pdf_preflight.preflight_justice_pdf()` as a
bounded, standard-library-only intake check. It verifies the declared
`application/pdf` media type, a PDF version marker within a bounded prefix,
an EOF marker near the end, a maximum byte size, and the SHA-256 of the exact
raw body.

This is explicitly not a PDF parser. It does not inspect the PDF object graph,
decompress streams, establish encryption status, detect all active content,
or extract text. Those properties remain unknown. A positive result is only
`pdf_container_candidate_pending_parser`; it cannot enter identity
verification or canonical promotion.

No PDF parsing dependency has been added to `pyproject.toml`. A full parser
must be selected only after its licence, maintenance/security posture,
resource limits, malformed-file behavior, and offline installation impact
have been reviewed. The parser must be isolated from the raw archive and
covered by adversarial synthetic tests before it can feed the identity
candidate extractor.

Synthetic preflight tests were added but not executed. No real PDF decision
was fetched or parsed. No GitHub Actions were used.


## Bounded PDF text extraction adapter — 20 December 2026

Added `worldcore.justice_pdf_parser.parse_justice_pdf_document()` and
`tests/test_justice_pdf_parser.py`. The adapter uses the optional
`pypdf>=7.4.2,<8` dependency, declared under the `justice-pdf` extra so the
base WORLDCORE installation does not acquire a mandatory PDF dependency.
Install with `pip install -e ".[justice-pdf]"`.

The dependency review selected pypdf because its project metadata declares
BSD-3-Clause, Python >=3.10, and a pure-Python implementation. The reviewed
current release was 7.4.2 (19 December 2026). Published 2026 advisories
identified denial-of-service issues in older pypdf releases and list fixes
through 6.21.4; the declared minimum is newer than those patched versions.
This is a point-in-time review, not a guarantee against future advisories.
Dependency upgrades require a fresh advisory and licence review.

The adapter requires the PDF media type and shallow preflight markers, limits
raw bytes, page count, per-page text and total extracted text, and uses strict
PDF parsing. Encrypted PDFs are rejected without password attempts. It records
the exact raw-body SHA-256, parser ID/version, extracted-text SHA-256, page
numbers and page-text character offsets. OCR is disabled. The original bytes
are not modified or replaced.

Important limits:
- Page character offsets refer to the extracted text representation, not
  offsets in the original PDF bytes.
- Active-content status remains unknown; text extraction is not malware
  scanning or PDF sanitization.
- Byte/page/text caps are not an OS-level CPU or memory sandbox. Production
  ingestion must run the parser in a separately supervised, resource-limited
  process/container before processing untrusted documents.
- A parser result is only candidate text. It does not prove document
  authenticity, source-route correctness, faithful semantic extraction,
  identity, identifier classification, procedural links, or legal reuse.
- Parser output must still pass the existing candidate extractor and identity
  verification pipeline. Canonical promotion and legal reuse remain false.

Synthetic tests cover extraction from a minimal PDF fixture, exact raw-body
hash binding, page evidence, malformed input, media type, limits and encrypted
PDF rejection. Tests and Ruff have not been executed in this GitHub-only
operation. No live court PDF was fetched or parsed. No GitHub Actions were
used.



## PDF parser → identity pipeline integration — 20 December 2026

Added `evaluate_pdf_daily_decision_detail()` to the identity pipeline. The
adapter accepts one already captured detail response, invokes the bounded
optional pypdf parser, and checks the parser schema/status, exact raw-body
SHA-256, byte count, media type, extracted-text SHA-256, parser identity and
non-promotion flags before passing extracted text to the candidate extractor
and identity verifier.

A parser failure or failed parser-output binding is converted into a
quarantine assessment. A successful parser run can reach only
`identity_ready_for_human_review`; the PDF adapter does not authorize
canonical promotion, legal reuse, network access or persistence. The caller
must preserve the exact response in the raw archive before invoking the
adapter. The existing identity verifier still checks the daily/detail URI,
HTTP status, source court, source identifier, date, decision type and media
type. PDF active-content status remains unknown, and parser process isolation
is not enforced by this adapter.

Synthetic tests were added for a matching parser result flowing to human
review, parser/raw-body hash mismatch, and malformed-PDF quarantine. They
have not been executed. No live court PDF was fetched or parsed. No GitHub
Actions were used.


## Archive read-back gate before PDF parsing — 20 December 2026

Added `archive_and_evaluate_pdf_daily_decision_detail()` as the preferred
single-entry path for a captured PDF response. It first writes the exact
detail bytes and source-bound manifest, then reopens both files and checks
the byte-for-byte body, SHA-256, byte count, response URI/status/media type,
batch/item identity, daily-record fingerprint and explicit non-promotion and
legal-reuse flags. Only after all checks pass does it invoke the PDF identity
adapter.

A failed write, missing file, malformed manifest, body mutation or metadata
mismatch stops processing. A successful read-back is recorded as
`persisted_and_read_back_verified`. This is a local archive integrity gate,
not proof that the upstream detail endpoint is official or that the document
is authentic. The detail route remains unverified, source authenticity and
legal reuse remain unapproved, and canonical promotion remains disabled.

Two synthetic tests cover archive read-back followed by parser quarantine for
malformed fixture bytes, and tampering between archive write and read-back.
Tests and Ruff have not been executed. No live court document was fetched.
No GitHub Actions were used.


## Supervised PDF worker boundary — 20 December 2026

Added `worldcore.justice_pdf_worker` and
`worldcore.justice_pdf_isolated.parse_justice_pdf_isolated()`. The parent
launcher sends a bounded request to a separate Python process, applies a
wall-clock timeout, starts a new POSIX process session and terminates the
process group on timeout. The worker applies POSIX CPU-time, address-space,
open-file and core-dump limits before importing and invoking the optional
pypdf parser. The request carries the exact captured PDF bytes and the parser
continues to bind its result to their SHA-256 digest.

The PDF identity pipeline now calls this supervised launcher instead of
parsing the document in the main application process. Worker errors, invalid
JSON output, missing parser results and timeout failures enter the existing
quarantine path. Synthetic launcher tests cover request bounds, policy
validation, worker failures, invalid output and oversized output.

This is defense in depth, not a complete sandbox. POSIX resource limits are
not equivalent to a container or syscall policy. This implementation does
not disable network access, restrict filesystem reads, provide a dedicated
unprivileged identity, or guarantee memory limits on non-POSIX platforms.
The result explicitly reports resource-limit, network-isolation and
filesystem-isolation status separately. Production deployment still requires
an OS/container supervisor with network disabled, read-only/minimal
filesystem access, an unprivileged account, CPU/memory/PID limits and
temporary-directory isolation.

The worker is not a malware scanner or PDF sanitizer; active PDF content
remains unclassified. No live court PDF was fetched or parsed. The new tests
and Ruff have not been executed in this GitHub-only operation. No GitHub
Actions were created or used. Canonical promotion and legal reuse remain
false.
