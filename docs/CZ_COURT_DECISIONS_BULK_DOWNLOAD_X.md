# Czech Court Decisions — bulk download X

## Source
Dataset: https://huggingface.co/datasets/overthelex/cz-court-decisions

The dataset card declares 871,171 rows and approximately 2.05 GB across two
separately licensed configurations:

| Configuration | Declared rows | Dataset-card licence | Scope |
|---|---:|---|---|
| justice | 539,622 | CC BY 4.0 | District, regional and high courts, 2020–2026 |
| czcdc | 331,549 | CC BY-NC-SA 4.0 | Supreme, Supreme Administrative and Constitutional Courts, 1993–2023 |
| Total | 871,171 | Mixed | Mixed |

These are dataset-card declarations, not a local download receipt or an
independent unique-decision audit. The card's top-level metadata also displays
CC BY-NC-SA 4.0; preserve per-configuration terms and review the underlying
source terms before redistribution, commercial use, or AI training.

## Bulk download

Run locally in Termux, Ubuntu, or another Python environment with network access:

```bash
cd ~/GLOBALBROKERAI-WORLDCORE-
python -m pip install --upgrade huggingface_hub
PICO_LEGAL_DATA_DIR="$HOME/GLOBALBROKERAI-DATA/cz-court-decisions" \
  python scripts/download_czech_court_decisions.py
```

The script downloads all Parquet files in the dataset repository and writes
`download-manifest.json` with file sizes and SHA-256 checksums. Expected disk
space should exceed the dataset-card size of 2.05 GB to allow for metadata and
temporary/cache overhead.

## Import and licence separation

- Keep `justice` and `czcdc` separated in storage, indexes, and licence metadata.
- Do not use the `czcdc` CC BY-NC-SA configuration for commercial service or
  commercial model training without separately verified permission.
- CC BY 4.0 on the `justice` configuration does not by itself settle every
  underlying database, privacy, source-term, or AI-training question.
- Do not remove attribution or anonymization.
- Do not commit downloaded Parquet payloads to this Git repository.
- Importer must retain original source IDs, ECLI, court, case number, dates,
  source URL, licence configuration, and content hash.
- Extract operative part (výrok) separately from reasoning only with text offsets,
  extraction method, and verification status. Never label a guessed segment as
  a verified operative part.

## Completion evidence

A download is complete only when the local manifest exists and lists all
Parquet files with non-zero sizes and SHA-256 hashes. The manifest must then be
extended with actual Parquet row counts and a deduplication report before the
corpus can be marked imported.

## Current repository status

- Bulk downloader script: committed.
- Dataset source and declared counts: catalogued.
- Actual bulk download: not run by this GitHub commit.
- Local file hashes / Parquet row counts / unique decision count: pending.
- Rights review and commercial/AI-training approval: pending.
- GitHub Actions: not used.
