# Czech court file-number and decision catalogue — exhaustive capture specification

Status date: 2026-12-20
Branch: feature/asia-world-core-x

## Objective

Capture every publicly accessible Czech court decision and every file-number reference that can be evidenced from an official/public source. Preserve the exact source form. Do not claim completeness for unpublished, closed, restricted, non-digitized or non-public case files.

## Critical distinction: file number vs. document reference

Never merge these identifiers:

- `spisova_znacka` / file number: identifies the court case file (for example the portal's structured senate / registry / number / year fields).
- `cislo_jednaci` / document reference: identifies a particular court document or act in the case; it may include a suffix after a hyphen.
- `ECLI`: European Case Law Identifier, where assigned.
- `source_record_id`: identifier assigned by the publication platform.
- `case_id`: internal GLOBALBROKERAI identity, assigned only when evidence supports a case-level grouping.

The public Justice portal search form exposes structured file-number inputs (senate, registry, number, year) and court selection. A public decision detail may instead display a document number under the label “Číslo jednací”. Therefore, do not populate `file_number_raw` from a `cislo_jednaci` field, or vice versa, without explicit source evidence.

Official portal: https://rozhodnuti.justice.cz/
Official open-data documentation: https://rozhodnuti.justice.cz/opendata/

## Publicly documented Justice.cz coverage

The Ministry's open-data API is organized by publication date:
- year catalogue: `/api/opendata`
- month catalogue: `/api/opendata/{year}`
- day catalogue: `/api/opendata/{year}/{month}`
- decision list: `/api/opendata/{year}/{month}/{day}`
- decision lists are paginated by 100; page 0 is the first page.

The portal describes anonymized decisions from district, regional and high courts. This is not the entirety of the Czech judiciary. The public search UI also lists Supreme Court, Supreme Administrative Court and Constitutional Court, but their publication collections must be harvested through their own official sources/adapters, not inferred from the Justice.cz open-data counts.

## Mandatory per-decision record

Each discovered decision must preserve:

1. Court: original court label, normalized court ID, court version/validity period, branch/panel where explicit.
2. Identifiers: exact file number, exact document number, ECLI, source record ID, all source URLs.
3. Dates: decision date, publication date, legal-effect/finality date only where explicit, retrieval timestamp.
4. Decision: type, instance/review stage, operative part, reasoning and document bytes/hash when permitted.
5. Judicial personnel: exact name and separately evidenced role (single judge, presiding judge, rapporteur, panel member, lay judge, clerk). Never infer a role from a generic “author” label.
6. Procedure: case-level grouping and appeal/review relations only when explicit evidence links records.
7. Subject: legal area, cited provisions, keywords, outcome.
8. Data governance: anonymization, personal-data handling, source terms, reuse and AI-training permission status.
9. Provenance: raw source URI, retrieval time, HTTP metadata, raw-response hash, parser/version, evidence locator, verification state.

## File-number extraction rules

- Store source text exactly in `file_number_raw` and `docket_number_raw` only after confirming which source label it belongs to.
- Normalize into components only with a court-specific, versioned parser; retain raw form permanently.
- For Justice portal structured search, capture senate, registry, number and year as separate source fields if the actual search/list response exposes them.
- Preserve leading zeros, spaces, punctuation, suffixes and historical notation in raw values.
- Do not assume one universal Czech format across all court types or historical periods.
- Do not derive a case file number from the document number's numeric prefix.
- If a decision text mentions other case numbers, store them as cited references, not as the decision's own file number.
- If anonymization replaces a file number with a placeholder, store null plus an extraction status; never reconstruct it.
- A single case can have many decisions/documents. Store one decision record per decision and connect them through an evidenced case identity and procedural graph.

## Source adapters to cover

1. Justice.cz public decision database and open-data API (district, regional, high courts as described by the portal).
2. Supreme Court official decision database and collections.
3. Supreme Administrative Court official decision database.
4. Constitutional Court NALUS.
5. Historical collections and archives, including Vážný and Bohuslav collections where digitized and legally reusable.
6. EU Court of Justice / General Court (CURIA/InfoCuria) for Czech proceedings and references.
7. European Court of Human Rights HUDOC for Czech respondent-state cases.
8. Other official publication repositories identified during source discovery.

Each adapter requires a separate source registry entry, live response capture, schema version, terms review, parser, fixture, pagination test, and audit receipt.

## Batch accounting

Every run must report separate counters:
- `catalogue_entries_expected`
- `decision_records_retrieved`
- `decision_records_parsed`
- `file_numbers_extracted`
- `file_numbers_missing_or_redacted`
- `unique_source_records`
- `duplicate_source_records`
- `candidate_case_groups`
- `verified_case_groups`
- `rejected_records`
- `quarantined_records`
- `records_with_unknown_rights`
- `records_approved_for_reuse`
- `records_approved_for_ai_training`

Counts must never be substituted for one another. A count of decisions is not a count of cases or unique file numbers.

## Current acquisition status

- Annual Justice.cz catalogue snapshot: captured in `data/source_snapshots/justice_year_catalogue_2026-12-20.json`.
- Declared annual total in that snapshot: 622,514; not independently deduplicated.
- Monthly catalogue payloads: not yet captured.
- Daily catalogues and decision-list pages: not yet captured.
- Exact live JSON schema for daily entries and detail links: not yet verified by a raw HTTP capture.
- Decision records imported: 0.
- File numbers extracted from a complete source corpus: 0.
- Full coverage of all Czech courts: not established.
- Rights review and AI-training permissions: pending.

## Next acquisition gate

Before a bulk import, run a small local live capture (no GitHub Actions) against one year → one month → one day → page 0 → one detail link. Preserve exact raw response bytes and headers, compute SHA-256, validate field labels and links, then create sanitized fixtures. Only after that, run paginated acquisition and save source receipts plus decision metadata. Store full decision texts in a controlled data store, not automatically in a public Git repository.

## Verification references

- Ministry of Justice open-data API description: https://rozhodnuti.justice.cz/opendata/
- Public Justice portal file-number search form: https://rozhodnuti.justice.cz/
- Example public detail showing a “Číslo jednací” label and a separately linked subsequent-instance decision: https://rozhodnuti.justice.cz/rozhodnuti/?id=c4227a63-bbd0-4ab8-b5f1-be5b3bb5fe97

This document is an acquisition specification and status register, not evidence that the underlying corpus has already been downloaded.
