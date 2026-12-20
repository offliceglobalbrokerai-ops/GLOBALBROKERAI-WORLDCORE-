# Czech e-Sbírka OpenData: download status and execution gate

Updated: 2026-12-20

## Current verified status

- The repository contains a streaming SQLite importer:
  `scripts/import_cz_esbirka_open_data.py`.
- Its malformed escaped-newline sequence in the SHA-256 streaming block was fixed.
- A downloader was added:
  `scripts/download_cz_nkod_distributions.py`.
- The downloader discovers only explicit HTTPS distribution URLs in a locally supplied NKOD DCAT JSON/JSON-LD catalog. It records HTTP status, content type, compressed and decompressed SHA-256 hashes, and local paths.
- No source distribution bytes have yet been downloaded by this ChatGPT session. No legal records have been imported. No tests are claimed as executed.

## Primary official NKOD datasets

The following dataset IRIs are the first ingestion targets:

| Dataset | NKOD dataset IRI |
|---|---|
| Legal act – version (all published versions and relations) | https://data.gov.cz/zdroj/datových-sad/00007064/1296131372 |
| Legal act – version fragment | https://data.gov.cz/zdroj/datových-sad/00007064/1296131447 |
| Legal act – binary file | https://data.gov.cz/zdroj/datových-sad/00007064/1296384381 |
| Legal act – metadata | https://data.gov.cz/zdroj/datových-sad/00007064/1296131831 |

The official OpenData manual describes 43 datasets in total. The first ingestion wave must include the four datasets above; subsequent waves should add the remaining relevant datasets for amendment links, consolidation links, annual collections, dictionaries/code lists, and other legal-structure relations.

Official references:
- https://opendata.eselpoint.cz/dokumentace/Prirucka_OpenData_e-Sbirka.htm
- https://data.gov.cz/dataset?iri=https%3A%2F%2Fdata.gov.cz%2Fzdroj%2Fdatov%C3%A9-sady%2F00007064%2F1296131372

## Download and import sequence

1. Obtain a machine-readable NKOD DCAT catalog export and save it locally as `nkod-catalog.jsonld`.
2. Run:
   `python scripts/download_cz_nkod_distributions.py --catalog nkod-catalog.jsonld --out data/legal/cz_esbirka_downloads --manifest data/legal/cz_esbirka_download_manifest.json`
3. Inspect the manifest. Reject any distribution without HTTPS, successful HTTP status, a valid downloaded file, and both hashes.
4. Install the optional streaming parser:
   `python -m pip install ijson`
5. Import the downloaded JSON-LD payloads:
   `python scripts/import_cz_esbirka_open_data.py --database data/legal/cz_esbirka.sqlite3 --target 500000 data/legal/cz_esbirka_downloads/*.jsonld`
6. Record per-dataset counts, duplicate counts, source hashes, and import run IDs. Do not equate 500,000 records with 500,000 distinct laws or legal completeness.

## Hard limits and legal scope

- The e-Sbírka OpenData is the primary official source for Czech promulgated legal acts and their versions, fragments, metadata, and relations. Its published OpenData scope is filtered by the system's publication-state codes; it must not be described as proof that every historical legal item is present without a separate completeness audit.
- The e-Sbírka REST API requires registration and an issued access key. Do not store API credentials in Git.
- The OpenData catalog warns that identifiers and parts of the data structure may change through 15 January 2027. Preserve source identifiers and import snapshots; design re-syncs to be idempotent.
- Court decisions and case numbers are a separate corpus. They are not included merely by importing e-Sbírka legal-act datasets; acquire them from the relevant official court/judicial open-data sources in a separate pipeline.
- Large source packages and SQLite databases must remain outside Git history. Git stores code, schema, dataset manifest, import metadata, and verification reports only.
- No GitHub Actions are used or enabled by this work.
