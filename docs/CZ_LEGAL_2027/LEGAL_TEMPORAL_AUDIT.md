# Legal temporal interval audit

Read-only audit of `provision_version` intervals in the normalized SQLite legal
register. Intervals use the existing half-open convention `[valid_from, valid_to)`.

Errors: malformed dates, non-positive intervals, and overlaps for the same
provision. Warnings: gaps between adjacent known versions. A gap is not treated as
an error because the available source snapshots may be partial; the audit does not
infer a missing legal text or its effective date.

The audit checks stored rows only. It does not prove that the source import is
complete or that the dates have been legally interpreted correctly.

Run locally:
```bash
python -m pytest tests/test_legal_temporal_audit.py
python -m worldcore.legal_temporal_audit --database PATH_TO_LEGAL_DB
```
No network, installations, Actions, or writes to the database are performed.
