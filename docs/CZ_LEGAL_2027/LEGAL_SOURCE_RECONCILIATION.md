# Legal source reconciliation

## Purpose
Compare the identifiers imported for one source dataset with a separately prepared
inventory from the authoritative source. The tool reports missing, unexpected,
duplicated and malformed identifiers. It does not manufacture an inventory.

## Manifest format
```json
{
  "source_name": "legal-act",
  "source_uri": "official distribution URI",
  "records": [
    {"iri": "stable official IRI"},
    {"@id": "another stable official IRI"}
  ]
}
```

## Run
```bash
python -m worldcore.legal_reconcile \
  --database data/legal/legal.sqlite3 \
  --manifest data/legal/manifests/legal-act-inventory.json \
  --output data/legal/reports/legal-act-reconciliation.json
```

Exit codes: 0 means the supplied inventory and imported identifier sets match; 1 means
a discrepancy exists; 2 means the input or database could not be processed.

## Interpretation
A matched report proves only that the imported identifier set matches the supplied
inventory for that named dataset. It does not prove that the inventory itself is
complete, that all legal text fragments were imported, or that legal effects and dates
were interpreted correctly. A complete audit requires authoritative inventories for
every relevant dataset, version and fragment family, plus independent source validation.
