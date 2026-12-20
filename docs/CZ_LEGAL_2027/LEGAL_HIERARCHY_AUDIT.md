# Legal fragment hierarchy audit

Run after legal graph normalization:

```bash
python -m worldcore.legal_hierarchy_audit --database data/legal.sqlite3
```

The audit checks only explicit e-Sbírka source links between version fragments,
their parent fragments, and text fragments. It reports missing references as
warnings because a target may be in a dataset not yet imported. A parent or text
reference that resolves to the wrong record family is an error. Parent cycles among
the imported version-fragment records are errors.

Missing source hierarchy paths and missing text-fragment links are reported as
warnings; the audit does not infer a missing hierarchy from citation labels,
fragment IDs, or path strings. It does not decide the legal meaning or effect of
an amendment.

Exit codes: 0 means no structural errors; 1 means errors were found; 2 means the
audit could not run. No network access or GitHub Actions are used.
