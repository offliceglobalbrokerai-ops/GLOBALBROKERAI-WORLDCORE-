# Legal document and binary-asset audit

This read-only audit inspects mapped `act_version`, `version_fragment`,
`text_fragment`, and `related_document` records. It checks document identifiers,
reports absent content identifiers and titles, and resolves binary-file IRIs against
the records present in the selected import.

A reference missing from the current import is a warning, not proof that the source
document is absent: its record may be in another dataset or import batch. Missing
document IDs on a related-document record are structural errors. Missing version
document IDs, titles, and content IDs are warnings because the mapper preserves
source omissions and does not fabricate values.

The audit does not download, decode, render, or verify binary bytes. It does not
prove that every annex, table, image, map, or attachment has been imported.

Run locally:
```bash
python -m pytest tests/test_legal_document_asset_audit.py
python -m worldcore.legal_document_asset_audit --database PATH_TO_LEGAL_DB
```
No network, installations, Actions, or database writes are performed.
