# Streaming e-Sbírka importer

The OpenData catalogue includes large distributions: the official directory listing
currently exposes compressed JSON-LD files ranging from a few megabytes to more than
one gigabyte. The full-text fragment distributions therefore must not be loaded into
RAM as a single JSON object.

This implementation:
- streams the top-level `položky` / `@graph` array from plain JSON or gzip;
- hashes the original source file in bounded 1 MiB chunks;
- processes records in configurable batches (default 500) under one SQLite savepoint;
- commits the complete snapshot atomically only after the entire array is parsed;
- rolls back all rows and the snapshot marker if parsing, validation, or insertion fails;
- upserts by stable source IRI and records inserted/updated/unchanged counts.

Run:
```bash
python -m worldcore.legal_ingest_stream \
  --database data/legal/legal.sqlite3 \
  --source-name legal-act-fragment \
  --batch-size 500 \
  ./downloads/004PravniAktFragment.jsonld.gz
```

The OpenData guide documents distinct distributions for act versions, version fragments,
legal-act fragments, metadata, and binary files. The directory listing provides actual
distribution sizes; import all relevant datasets, not just the compact act catalogue.

This is still an ingestion layer, not a complete legal-text reconstruction engine.
Source relationships, temporal validity, effective dates, amendments and the complete
coverage reconciliation remain separate implementation and verification steps.
