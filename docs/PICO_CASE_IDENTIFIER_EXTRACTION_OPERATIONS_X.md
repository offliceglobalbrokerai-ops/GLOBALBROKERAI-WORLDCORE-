# PICO — Case Identifier Extraction Operations X

## Purpose

This stage extracts candidate identifiers from an already available JSONL source file. It does not download court data, bypass source access controls, or certify legal identity. Every output remains `unverified` until checked against the original source.

## Script

`scripts/extract_czech_case_identifiers.py`

Inputs:
- UTF-8 JSONL, one source record per line;
- a stable source ID;
- the official/source URI identifying the dataset or endpoint.

Output:
- UTF-8 JSONL candidate identifier records conforming to `schemas/pico_case_identifier_record.schema.json`;
- source row hash and JSON path locator;
- original identifier string and separate search-normalized value;
- verification state `unverified`.

## Example invocation

```bash
python scripts/extract_czech_case_identifiers.py \
  --input /path/to/source-decisions.jsonl \
  --output /path/to/pico-case-identifiers.jsonl \
  --source-id CZ-MOJ-JUSTICE-SNAPSHOT-YYYYMMDD \
  --source-uri https://rozhodnuti.justice.cz/
```

The script currently recognizes explicit identifier fields such as `spisová značka`, `case_number`, `docket_number`, `file_number`, `číslo jednací`, `ecli`, and `decision_id`. It also detects a limited set of common Czech case-number patterns in string fields. This is intentionally not a universal parser for every court, register, historical period, or foreign jurisdiction.

## Required next validation

1. Confirm the source dataset schema and map its actual field names.
2. Run the extractor against a small lawful source sample.
3. Validate candidate counts and false positives against original pages/documents.
4. Add court-specific parser profiles only with documented examples.
5. Deduplicate identifiers using court, jurisdiction, original value and time context; never merge on normalized text alone.
6. Review source terms, privacy, licence and commercial reuse before retaining or redistributing data.
7. Generate an import receipt with input/output hashes, row counts, parser version, rejection counts and reviewer status.

## Safety and completeness rules

- The extractor does not establish that a case number is genuine merely because it matches a pattern.
- It does not resolve a two-digit year to a century without source context.
- It does not infer a link between appeal instances from similar strings.
- It does not fetch decisions or participants.
- A missing identifier remains missing; it is never fabricated.
- Do not report extracted candidates as imported verified decisions.

## Current execution status

The script and tests are committed to the repository and have been re-read from GitHub. They have **not** been executed in the user's Termux/Ubuntu environment in this task. No source dataset was downloaded, no candidate batch was produced, and no new case identifiers were imported. The confirmed import count remains unchanged.
