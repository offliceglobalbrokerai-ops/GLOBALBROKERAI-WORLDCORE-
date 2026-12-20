# PICO e-Sbírka bulk download and import operations

## Purpose

This runbook documents the local, resumable path from official e-Sbírka open-data files to a SQLite staging archive. It does not claim that a catalogue inventory is downloaded, that every official record is present in OpenData, or that a staged source record is a fully normalized legal act.

## Official access and constraints

- OpenData catalogue: https://opendata.eselpoint.gov.cz/datove-sady-esbirka/
- e-Sbírka REST API information: https://e-sbirka.gov.cz/restful-api
- OpenData manual: https://opendata.eselpoint.gov.cz/dokumentace/Prirucka_OpenData_e-Sbirka.pdf
- REST manual: https://opendata.eselpoint.gov.cz/dokumentace/Prirucka_REST_API_e-Sbirka.pdf
- Ministry information about the transition: https://zakony.gov.cz/omezeni-esbirky-spojene-s-postupnym-spoustenim-elegislativy-do-ostreho-provozu

The REST API is not anonymous: register the client using the Ministry's form and send it through the data mailbox specified on the official API page. The Ministry reviews the request and issues an access key and usage conditions if approved. Put the key only in a local secret manager/environment variable when an authenticated adapter is later implemented; never commit it.

The Ministry currently recommends production integration with OpenData/REST API after 15 January 2027 because fragment identifiers and parts of the data structure may change before then. During this transition, preserve original payloads and isolate parsing behind a versioned adapter.

## 1. Prepare local storage

Use a storage location with enough free space for the compressed files, SQLite database, WAL files, and temporary files. The largest listed distributions are multi-gigabyte. Keep the payloads and database outside Git history.

Example for Termux/Android USB storage:

```bash
git pull origin feature/asia-world-core-x
mkdir -p /storage/07AF-07ED/PICO/ESBIRKA
export PICO_LEGAL_DATA_DIR=/storage/07AF-07ED/PICO
```

## 2. Install the optional streaming parser

```bash
python -m pip install -r requirements-legal-ingest.txt
```

The importer uses `ijson` so that large JSON-LD arrays can be parsed incrementally instead of loading the complete file into RAM.

## 3. Download small dictionaries first

Start with the smaller reference datasets. This tests the source connection and verifies the downloader without immediately transferring the largest files.

```bash
python scripts/download_esbirka_open_data.py \
  --output /storage/07AF-07ED/PICO/ESBIRKA \
  --workers 2 \
  --only \
  012CiselnikSbirka.jsonld.gz \
  013CiselnikTypFragmentu.jsonld.gz \
  014CiselnikTypZneni.jsonld.gz \
  015CiselnikKategoriePravnichAktu.jsonld.gz \
  016CiselnikTypPravniAkt.jsonld.gz \
  017CiselnikPodtypuPravnichAktu.jsonld.gz \
  018CiselnikUzemniPlatnost.jsonld.gz \
  019CiselnikTypVazba.jsonld.gz \
  021CiselnikStavVyhlaseniAktu.jsonld.gz
```

The downloader checks the HTTPS host, resumes partial files when the server supports byte ranges, validates gzip integrity, and writes SHA-256 values to `download-manifest.json`. It does not yet compare against a separately published official checksum if one is available; record that limitation in the import receipt.

## 4. Import downloaded dictionaries into SQLite

```bash
python scripts/import_esbirka_open_data.py \
  --input-dir /storage/07AF-07ED/PICO/ESBIRKA \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --only \
  012CiselnikSbirka.jsonld.gz \
  013CiselnikTypFragmentu.jsonld.gz \
  014CiselnikTypZneni.jsonld.gz \
  015CiselnikKategoriePravnichAktu.jsonld.gz \
  016CiselnikTypPravniAkt.jsonld.gz \
  017CiselnikPodtypuPravnichAktu.jsonld.gz \
  018CiselnikUzemniPlatnost.jsonld.gz \
  019CiselnikTypVazba.jsonld.gz \
  021CiselnikStavVyhlaseniAktu.jsonld.gz
```

The importer stores immutable source payload JSON per source item, dataset name, source identifier, payload hash, and dataset-level import receipt. It records duplicates and items without source identifiers separately. It does not yet map every source predicate to the normalized legal-act schema; that mapping requires validation against actual downloaded examples and the then-current JSON-LD context.

## 5. Next dataset batches

After successful dictionary import, proceed in this order:

1. `002PravniAkt.jsonld.gz` — legal act identities and catalogue metadata.
2. `001PravniAktZneni.jsonld.gz` — versions and temporal information.
3. `006PravniAktMetadata.jsonld.gz` and `007PravniAktKonsolidacniVazba.jsonld.gz` — metadata and consolidation relationships.
4. `008PravniAktOdkaz.jsonld.gz` and `009PravniAktSouvisejiciDokument.jsonld.gz` — reference graph and related documents.
5. `003PravniAktZneniFragment.jsonld.gz` and `004PravniAktFragment.jsonld.gz` — large text fragment distributions.
6. Remaining code lists, binary-document references, collection-year registries, CzechVOC vocabularies and other distributions.

Do not attempt the largest fragment files until the small batches have been imported and the SQLite database has been backed up and checked.

## 6. Create an explicit year/month coverage scaffold

Create twelve `not_checked` rows for each year in a source collection's verified range. This is a tracking scaffold only; it does not assert that a month contains acts or that the source has been queried.

```bash
python scripts/init_legal_month_coverage.py \
  --source-family CZ_ESBIRKA \
  --collection SB \
  --jurisdiction CZ \
  --start-year 1945 \
  --end-year 2026 \
  --output /storage/07AF-07ED/PICO/coverage/esbirka-sb-1945-2026.jsonl
```

Use separate ledgers for each collection/source family and its verified coverage range. Do not assign a historical start year to a collection without source evidence. Each generated row remains `not_checked` until an authoritative monthly query and import reconciliation have been captured.

## 7. Required post-import checks

- Re-run the downloader: intact files should report `already_present` and a SHA-256.
- Compare file hashes with the download manifest.
- Run `PRAGMA integrity_check;` on the SQLite database.
- Compare source item counts with importer receipt counts.
- Run the read-only SQLite validator and save its report:

```bash
python scripts/validate_legal_staging_db.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --report /storage/07AF-07ED/PICO/pico_legal_staging.validation.json
```
- Review missing source IDs and duplicate counts.
- Preserve the original gzip files; never use normalized output as a replacement for source data.
- Keep an immutable copy of each import report and manifest beside the database backup.
- Mark a month/year complete only when official chronology counts reconcile with unique imported act identities; an imported dataset alone is not proof of monthly completeness.

## 8. Known limitations

- The current 45-file inventory was catalogued earlier; all entries were marked not downloaded at the time of that snapshot.
- This runbook and scripts do not themselves download data. A download is confirmed only by a local manifest with bytes and SHA-256.
- OpenData documentation limits distributions to specified publication workflow statuses. OpenData is not proof that every internal e-Sbírka workflow record is present.
- REST API access requires registration and an issued key; no API call is performed by these scripts.
- The parser stores raw source entities. Full normalized version/provision/amendment mapping, year-month reconciliation, court decisions and historical archive sources remain separate work.
- Dataset licence and reuse metadata must be checked per distribution and per external source before redistribution or commercial use.


## 9. Normalize legal act identities and temporal versions

After the raw datasets `002PravniAkt.jsonld.gz` and `001PravniAktZneni.jsonld.gz` have been downloaded and imported into SQLite, run the two evidence-based adapters separately:

```bash
python scripts/normalize_esbirka_acts.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output /storage/07AF-07ED/PICO/normalized/cz_esbirka_acts.jsonl

python scripts/normalize_esbirka_versions.py \
  --database /storage/07AF-07ED/PICO/pico_legal_staging.sqlite3 \
  --output /storage/07AF-07ED/PICO/normalized/cz_esbirka_versions.jsonl
```

Each command writes a JSONL output and a companion report. The identity adapter does not invent dates or repeal states. The version adapter preserves source version codes, effective dates, parent-act IRIs and fragment references; unknown version codes remain neutral until their official code-list meaning is verified. Neither adapter runs against the repository inventory alone: the relevant source distribution must exist in the local staging database first.
