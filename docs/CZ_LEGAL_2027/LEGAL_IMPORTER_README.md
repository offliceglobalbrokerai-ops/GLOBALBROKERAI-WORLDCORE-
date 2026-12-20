# Legal ingestion module

## Current capability
The module `worldcore.legal_ingest` imports locally downloaded e-Sbírka JSON-LD snapshots
into SQLite. It supports plain JSON-LD and gzip-compressed JSON-LD, stores source snapshot
hashes, preserves original record properties, and performs idempotent upserts by stable
source IRI.

## Run
```bash
python -m worldcore.legal_ingest \
  --database data/legal/legal.sqlite3 \
  --source-name legal-act-fragment \
  --source-uri "https://opendata.eselpoint.cz/" \
  ./downloads/pravni-akt-fragment.jsonld.gz
```

Use one `--source-name` per official dataset (for example act, act-version, fragment,
binary-file, and related-act datasets). Keep original downloaded files in an immutable
snapshot archive outside Git unless there is a specific reason to version a small fixture.

## Important limits
- This is an offline snapshot importer, not a live API connector.
- It does not yet reconstruct authoritative legal text from all fragment types.
- It does not yet reconcile every source identifier against the complete official catalogue.
- It does not infer legal effect, validity, or effective dates from unrecognized fields.
- API access requires registration and a secret key; never commit that key.
- Production API integration should be verified against the post-15 January 2027 schema.

## Source dataset families
The official OpenData manual describes separate datasets for legal acts, act versions,
fragments, and binary files. Import all required distributions and preserve their source
dataset identity; importing only the act catalogue is not full-text coverage.
