# Legal provision structure audit

## Purpose
Checks the structure of imported e-Sbírka version fragments and text fragments:
fragment identifiers, duplicate identifiers within each family, hierarchy path
syntax, exactly one linked text fragment, target family, and non-empty text.

## Interpretation
Missing source data is not reconstructed. A reference whose target is not in the
current import is a warning, not proof that the target does not exist. Malformed
hierarchy paths and duplicate IDs within a family are errors.

The hierarchy syntax check is structural only; it does not interpret path segments
as statutory paragraphs or establish that every paragraph, letter, point, annex,
or footnote has been imported. The report always sets
`complete_legal_text_proven=false`.

## Local test
```bash
python -m pytest tests/test_legal_provision_structure_audit.py
```
No network calls, installs, GitHub Actions, or automatic legal-text changes.
