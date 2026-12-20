# Czech court decisions — ingestion, audit and legal-data boundaries

## Dataset and partitions

Upstream: https://huggingface.co/datasets/overthelex/cz-court-decisions

The upstream dataset card currently describes 871,171 records split into two independently licensed configurations:

| Partition | Expected rows | Declared license | GLOBALBROKERAI handling |
|---|---:|---|---|
| `justice` | 539,622 | CC BY 4.0 | Separate commercial-review candidate; attribution and source terms must be preserved |
| `czcdc` | 331,549 | CC BY-NC-SA 4.0 | Non-commercial only unless separate written permission is obtained |

Do not merge the partitions into a single commercial product or imply that the entire 871,171-record corpus is commercially cleared. The Hugging Face repository's top-level metadata says CC BY-NC-SA 4.0; inspect the dataset card and partition-level notices at retrieval time.

## Download

From the repository root in Termux:

```bash
bash scripts/legal/download_czech_court_decisions.sh
```

Keep downloaded data out of Git commits; the repository stores acquisition and audit tooling only.

## Verify the download

Install the Parquet reader:

```bash
python -m pip install pyarrow
```

Run:

```bash
python scripts/legal/audit_czech_court_decisions.py
```

Or specify another directory, including a mounted USB destination:

```bash
python scripts/legal/audit_czech_court_decisions.py "/storage/XXXX-XXXX/GLOBALBROKERAI/judikatura"
```

Before building a field mapper, inspect the actual columns and physical types in each partition:

```bash
python scripts/legal/inspect_czech_court_decisions_schema.py
```

Or pass a custom dataset directory as the first argument. The command writes `schema-inventory.json`, groups files by schema fingerprint, and does not alter source Parquet files or guess semantic mappings.

The audit creates:
- `sha256-manifest.json`: per-file relative path, partition, row count, byte size and SHA-256.
- `audit-report.json`: observed counts compared with the upstream card's expected counts, missing partitions and errors.

An audit passes only when both partitions are present and their row counts match the declared expectations. A failed audit does not delete or rewrite downloaded source data.

## Normalized record requirements

Preserve each original row and add normalized metadata without overwriting source values:
- stable internal record ID; source dataset, source file and source row identity
- jurisdiction (CZ), court and court level
- case number / spisová značka; ECLI
- decision type, decision date and publication date
- judge / rapporteur where present
- subject, keywords and cited provisions
- full text and original source URL
- partition, license identifier and attribution text
- retrieval timestamp, upstream revision and SHA-256
- verification state, duplicate group and normalization version

Missing values must remain null; do not infer a case number, court, date or legal provision from unverified text.

## Czech legislation registry and historical wording schema

Initialize the empty legislation registry in the same SQLite database used for staged decisions:

```bash
python scripts/legal/init_czech_legislation_registry.py
```

Or initialize a separate database:

```bash
python scripts/legal/init_czech_legislation_registry.py --db "/path/to/czech-legal-registry.sqlite3"
```

The schema provides separate structures for source provenance, legal acts, legal events, provision hierarchy, provision wording versions, amendment links, decision-to-provision references and ingestion runs. Temporal wording uses `valid_from` and `valid_to`; citations retain their raw label and remain unresolved until verified.

This command initializes database structure only. It does not download, populate or verify Czech statutes, historical amendments or consolidated wording. Dates and links must be populated from authoritative sources with source-level evidence. A decision citation must not be assigned to a legal wording version unless the relevant date context and source are verified.

## SQLite staging import

After the Parquet audit and schema inventory, an optional local SQLite staging database can be created:

```bash
python scripts/legal/import_czech_court_decisions_sqlite.py
```

Pass a custom dataset directory as the first argument, or select an output database:

```bash
python scripts/legal/import_czech_court_decisions_sqlite.py "/storage/XXXX-XXXX/GLOBALBROKERAI/judikatura" --db "/storage/XXXX-XXXX/GLOBALBROKERAI/judikatura.sqlite3"
```

The importer:
- keeps source partitions in separate SQLite tables (`decisions_justice`, `decisions_czcdc`, `decisions_unclassified`);
- stores each original row as JSON without renaming columns or inferring legal meaning;
- records a deterministic record ID, relative source path, source row number, source-file SHA-256 and declared license status;
- skips files whose content hash was already imported and safely rebuilds changed or interrupted file imports;
- does not modify or delete original Parquet files.

This is a staging layer, not a verified legal search index. The `justice` commercial status is deliberately marked for legal review because the dataset's top-level license metadata conflicts with its partition-level declaration. Do not sell or sublicense the combined database on the basis of this import.

## Verify SQLite staging integrity

After import, compare the SQLite staging database with the local Parquet tree:

```bash
python scripts/legal/verify_czech_court_decisions_sqlite.py
```

Or specify paths:

```bash
python scripts/legal/verify_czech_court_decisions_sqlite.py "/path/to/cz-court-decisions" --db "/path/to/judikatura-staging.sqlite3"
```

The verifier checks source/import row counts per Parquet file, source SHA-256 values stored with imported records, unique source-row identities, provenance fields and a configurable sample of JSON payloads. It writes `sqlite-verification-report.json` and returns a non-zero exit code on discrepancies.

A PASS means only that the staging import matches the inspected local source files under these checks. It does not establish that the dataset is all Czech case law, that its legal metadata is semantically correct, or that commercial reuse is permitted.

## Local lexical search

Once the SQLite staging import exists, search the preserved source JSON with:

```bash
python scripts/legal/search_czech_court_decisions.py "spisová značka"
```

Optional arguments:

```bash
python scripts/legal/search_czech_court_decisions.py "NSS" --partition justice --limit 50
python scripts/legal/search_czech_court_decisions.py "ECLI" --db "/path/to/judikatura-staging.sqlite3"
```

The CLI creates and lazily fills an FTS5 text index when the local SQLite build supports it; otherwise it uses a parameterized substring search. The index is derived and rebuildable; original JSON records remain authoritative. Results include partition and license status.

This is lexical search only. It does not yet provide verified filters for case number, ECLI, court, judge, decision date or cited statute. Those require schema inspection and source-specific field mapping before they can be safely exposed as structured filters.

## Official Ministry of Justice open data

The Ministry documents a REST API organized by publication year, month and day. Day results are paginated in pages of 100; detailed records are fetched through links returned by the API. This is a separate acquisition stream and should be stored separately from the Hugging Face snapshot until deduplication and license review are complete.

Documentation: https://rozhodnuti.justice.cz/opendata/

The public API page describes anonymized decisions and download endpoints but does not, by itself, establish a blanket commercial license. Obtain and preserve applicable reuse terms before commercial distribution.

## Release gate

No data package may be labeled "complete", "verified" or "commercially licensed" until:
1. the actual files are present;
2. both partitions pass row-count and checksum audit;
3. source revision and retrieval date are recorded;
4. provenance and license notices are retained per record;
5. duplicate and schema checks are completed;
6. commercial review clears the exact partition and intended use.
