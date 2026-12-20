# Consolidation instruction audit

This audit validates the source-backed links in normalized records of family
`consolidation_relation`:

- amendment fragment (`amendment_fragment`);
- source fragment (`source_fragment`);
- target fragment (`target_fragment`).

Each endpoint must contain exactly one explicit source IRI. Missing or multiple
endpoints are structural errors. If an endpoint is not present in the imported
records, the audit reports a warning because its dataset may not have been loaded.
If an endpoint resolves to a record outside the `version_fragment` family, the
audit reports an error.

A missing effective date or instruction code is a warning; the audit does not
invent either value. It does not interpret instruction codes, apply changes, or
generate consolidated statutory text. Those steps require verified source
vocabularies and tested operation semantics.

Run locally:

```bash
python -m worldcore.legal_consolidation_audit --database data/legal.sqlite3
```

Exit codes: 0 = no structural errors, 1 = structural errors, 2 = execution error.
No network access or GitHub Actions are used.
