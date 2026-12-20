# Canonical legal graph staging importer

## Pipeline
1. Download official OpenData snapshots separately.
2. Import original JSON-LD using `worldcore.legal_ingest`.
3. Run this staging mapper using `worldcore.legal_graph_ingest`.
4. Reconcile source identifiers using `worldcore.legal_reconcile`.
5. Only after source and field-level validation, project verified facts into the temporal
   provision model and legal relationship graph.

## Run
```bash
python -m worldcore.legal_graph_ingest --database data/legal/legal.sqlite3
```
Filter to one imported dataset:
```bash
python -m worldcore.legal_graph_ingest --database data/legal/legal.sqlite3 --source-name 001PravniAktZneni
```

The staging table retains source name, stable source identifier, source type, original
payload hash, mapped JSON, unknown field list and mapper version. Running it repeatedly
is idempotent. Unsupported record families remain visible as `unmapped`.

This stage does not infer a provision's legal validity from a document's metadata.
In particular, distinct effective dates on version fragments and consolidation
instructions remain explicit source facts for a later verified temporal projection.
