# Justice.cz monthly catalogue capture plan

Snapshot date: 2026-12-20
Branch: feature/asia-world-core-x

## Verified source contract

The Ministry of Justice documents the REST hierarchy as:
1. `/api/opendata` — years and declared annual counts;
2. `/api/opendata/{year}` — months in a year, declared monthly counts and links to month/day catalogues;
3. `/api/opendata/{year}/{month}` — days in a month, declared daily counts and links to daily decision lists;
4. `/api/opendata/{year}/{month}/{day}` — paginated decision list.

The official documentation states that the day list is paginated in pages of 100 and the first page is page 0. Coverage described by the portal is anonymized decisions from district, regional and high courts.

Official documentation: https://rozhodnuti.justice.cz/opendata/

## Annual catalogue entries to expand

The annual values below were copied from the captured year catalogue snapshot. They are source-declared counts, not independently deduplicated decision totals.

| Year | Declared annual count | Monthly catalogue endpoint | Monthly capture |
|---:|---:|---|---|
| 2020 | 797 | https://rozhodnuti.justice.cz/api/opendata/2020 | pending live capture |
| 2021 | 150939 | https://rozhodnuti.justice.cz/api/opendata/2021 | pending live capture |
| 2022 | 181861 | https://rozhodnuti.justice.cz/api/opendata/2022 | pending live capture |
| 2023 | 85462 | https://rozhodnuti.justice.cz/api/opendata/2023 | pending live capture |
| 2024 | 61203 | https://rozhodnuti.justice.cz/api/opendata/2024 | pending live capture |
| 2025 | 71514 | https://rozhodnuti.justice.cz/api/opendata/2025 | pending live capture |
| 2026 | 70738 | https://rozhodnuti.justice.cz/api/opendata/2026 | pending live capture |

## Capture status

- Annual catalogue snapshot: captured and committed.
- Monthly endpoint URLs: enumerated from the official documented hierarchy.
- Monthly JSON payloads: **not captured in this run**.
- Monthly record counts: unknown until live payload capture.
- Daily catalogues: not captured.
- Decision records: not imported.
- Unique decision count: not certified.
- Legal reuse and AI-training rights: not approved.

## Required receipt fields for each monthly response

`source_uri`, `retrieved_at_utc`, `http_status`, `content_type`, `etag`, `last_modified`, `raw_body_sha256`, `raw_body_bytes`, `year`, `month`, `declared_count`, `record_count`, `schema_version`, `capture_status`.

Do not infer missing months or monthly counts from annual totals. Do not mark a month captured until the raw response has been retrieved and hashed. The live payload shape must be validated before relying on field names.

## Operational note

The current execution environment could not resolve the justice.cz host during this continuation. No live monthly API response was obtained. Retry from the user's local Termux/Ubuntu environment using the existing bounded HTTPS transport and audit runner; do not use GitHub Actions.
