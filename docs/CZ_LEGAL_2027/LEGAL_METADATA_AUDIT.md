# Legal metadata audit

## Purpose
`worldcore/legal_metadata_audit.py` validates the technical integrity of imported
`legal_act_metadata` records. It checks metadata identifiers, links to legal-act
records, date syntax, date interval ordering, and selected descriptive fields.

## Severity
- Missing metadata ID, missing act IRI, duplicate metadata ID, wrong linked record
  family, malformed dates, and reversed intervals are errors.
- An act not present in the current import, missing display fields, or missing ELI
  are warnings. The referenced record may be in another dataset or snapshot.
- No date is inferred and no legal effect is determined.

## Output
The report includes issue and warning lists and always sets
`legal_completeness_proven=false`. A clean technical audit is not proof that every
Czech legal act or every legal metadata record has been imported.

## Local test
```bash
python -m pytest tests/test_legal_metadata_audit.py
```
No network access, GitHub Actions, downloads, or automatic installs are used.
