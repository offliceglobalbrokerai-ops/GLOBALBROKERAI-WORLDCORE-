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


## Strict document validation

The parser now requires commas between records, rejects trailing commas and non-object
array members, and validates the end of the document instead of silently ignoring
trailing garbage. The currently supported JSON-LD shape requires the graph array to be
the final property of its containing object. Exports with additional properties after
the graph array must be schema-reviewed before support is added; they are rejected,
not partially imported. The whole import is rolled back on any such parse failure.


## Snapshot identity validation

Every record must have a non-empty stable `iri` or `@id`. A duplicate identifier
within one input snapshot is rejected as a source-data conflict; it is not silently
interpreted as a second version or an update. Duplicate detection uses a temporary
SQLite table with a primary key, keeping the identifier check outside the Python
record batch and allowing the surrounding savepoint to roll back all imported rows
and the snapshot marker on failure. Repeated identifiers across separate successful
snapshots remain valid and are reconciled as updates when their payload changes.
