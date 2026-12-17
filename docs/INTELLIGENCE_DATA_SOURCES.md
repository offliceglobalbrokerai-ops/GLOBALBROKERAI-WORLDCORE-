# WORLDCORE Data Sources and CSV Exchange

## Current capability
WORLDCORE now supports a bounded, local CSV import/export workflow for the intelligence data core. It does not crawl websites, call third-party APIs, or sync external systems automatically.

### Import format
Required columns: `kind,name`. Optional columns: `description,tags`. Tags are comma-separated. Supported kinds are company, supplier, investor, customer, product, tender, patent, opportunity and person.

Limits: 1 MB per CSV payload and 1,000 records per import. Unknown columns, invalid kinds, missing names and empty imports are rejected. A caller must explicitly confirm that they have the right to import the supplied data. Every imported record retains the named source ID. Source and import history are persisted.

### API
- `POST /intelligence/import/csv` — JSON body: `source_id`, `csv_text`, `consent_confirmed: true`.
- `GET /intelligence/sources` — registered local CSV sources and import counts.
- `GET /intelligence/imports` — import history.
- `GET /intelligence/export.csv` — export current records as CSV.

All routes inherit WORLDCORE bearer-token middleware when tokens are configured. The import endpoint accepts CSV text, not an arbitrary remote URL. CSV is exported with standard quoting. Source registration means a local import source, not a verified external publisher.

## Next connectors
Live sources such as public tender feeds, company registries and partner APIs require separate adapters, per-provider terms review, user authorization, rate limits, provenance, update/delete reconciliation and retry policies. No live connector is claimed in this milestone.


## Repeat-import safety
CSV imports are transactional and idempotent per source identifier. A repeated row with the same record kind and case-insensitive name from the same source is skipped rather than creating another record. The API reports both `imported_count` and `skipped_duplicates`. The same company may still exist from a different source; cross-source entity resolution and merge decisions are deliberately not automatic.
