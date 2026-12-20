# Legal graph structural audit

Run after source ingestion and graph normalization:

```bash
python -m worldcore.legal_graph_audit --database data/legal.sqlite3
```

The audit checks required identity fields for mapped record families and reports
unmapped record families. It also checks references against the set of records
currently present in the audited graph.

An unresolved reference is a warning, not an automatic failure: a referenced record
may belong to another dataset that has not yet been imported. The audit does not
infer legal hierarchy, legal effect, repeal, or amendment semantics from labels or
IRI patterns. Those relationships must be established from the official source
records and their documented relationship fields.

Exit codes: 0 means no missing required fields; 1 means structural issues were found;
2 means the audit could not be executed. Warnings are included in the JSON report.
No network access or GitHub Actions are used.
