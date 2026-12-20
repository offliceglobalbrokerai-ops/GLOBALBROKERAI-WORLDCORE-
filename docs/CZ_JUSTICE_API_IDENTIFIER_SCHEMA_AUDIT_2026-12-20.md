# Justice.cz API schema audit — identifier ambiguity and acquisition contract

Audit date: 2026-12-20
Repository branch: feature/asia-world-core-x
Scope: public documentation and published OpenAPI specification; this is not a raw live-response capture.

## Evidence reviewed

- Ministry of Justice open-data documentation: https://rozhodnuti.justice.cz/opendata/
- Ministry-published OpenAPI specification repository: https://github.com/MSPotevrenadata/soudnirozhonduti_api/blob/main/YAML_rozhodnuti.yaml
- Published specification's day-list example and schema (OpenAPI path `/opendata/{rok}/{mesic}/{den}`).

## Confirmed API contract from documentation

- Catalogue hierarchy: years → months → days → decisions for a publication date.
- Day-list endpoint: `GET /api/opendata/{year}/{month}/{day}`.
- Pagination: 100 decisions per page; first page is `page=0`.
- List entries expose a detail URL. The published specification's example uses `/api/finaldoc/{uuid}`.
- The published specification example includes court label, identifier-like field, author, ECLI, subject, issue date, publication date, keywords, cited provisions and detail URL.

## Critical identifier ambiguity — do not silently normalize

The OpenAPI specification calls the field `jednaciCislo`, but its schema description says “Spisová značka”. Its example value is `14 C 263/2020-19`. The same published example separately exposes ECLI, but does not define a distinct field for a document-level `číslo jednací`.

This is a documentation-level naming/description ambiguity. Until a raw live list response and detail response are captured and compared with the official UI labels, ingestion must:
- preserve the exact source property name `jednaciCislo`;
- preserve the exact source value unchanged;
- store the value in a neutral source field such as `source_identifier_raw`;
- store the source's declared label/description verbatim;
- leave normalized `spisova_znacka` and `cislo_jednaci` unset;
- set `identifier_classification_status = "unverified"`;
- never infer the document number from the suffix or parse the value into a case identity.

This prevents a field named “jednaciCislo” from being mistaken for a verified document number when the same schema describes it as a file number.

## Pagination and completeness controls

The official documentation confirms 100 records/page and page numbering from zero. The public OpenAPI excerpt inspected documents the day path and example but does not fully specify a pagination parameter in the visible path schema. Therefore:
- implement page traversal only after confirming the live response behavior;
- stop only on an explicit empty page or documented terminal condition;
- record every requested page, status, item count and response hash;
- detect repeated page payloads and duplicate source IDs;
- reconcile the sum of daily source-declared counts against retrieved list-item counts;
- quarantine discrepancies; never silently mark a day complete.

## Acquisition receipt requirements

A real acquisition run must retain:
- request URL and query parameters;
- UTC retrieval timestamp;
- HTTP status and selected response headers;
- exact raw response bytes and SHA-256;
- parser name/version and schema fingerprint;
- source page and source record ID;
- detail fetch status and content hash;
- extraction outcomes for file number, document number, ECLI and court;
- rights/reuse review state.

Do not commit bulk decision text or personal data to the public repository by default. Keep fixtures sanitized and small.

## Counters for this audit

- Documentation pages reviewed: 2.
- Published OpenAPI day-list example inspected: 1.
- Raw live monthly/day/list/detail responses captured by this audit: 0.
- Production decisions imported: 0.
- Verified file numbers extracted by this audit: 0.
- Identifier field mappings approved: 0.

## Next step

Run a controlled local capture of one known publication date: page 0, page 1 if present, and one detail URL. Compare the raw JSON fields with the rendered decision detail page. Only then approve a versioned identifier mapping and implement the importer. No GitHub Actions are required.
