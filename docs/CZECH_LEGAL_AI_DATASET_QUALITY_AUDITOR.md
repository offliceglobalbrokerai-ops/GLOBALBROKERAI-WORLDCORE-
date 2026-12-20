# CZ Legal AI Dataset Quality Auditor X

## Purpose
Audits the integrity and internal quality signals of a candidate dataset manifest.
It checks manifest hashing, record structure, split leakage, duplicate content and
artifact identifiers, supplied text metrics, text-hash agreement, and provision
coverage against an explicit expected-ID denominator.

## Checks
- Dataset manifest ID is recomputed from its canonical payload.
- Every item must carry a valid source manifest ID, raw SHA-256, verified-integrity
  flag, and eligible rights-gate decision.
- All items with the same `group_key` must remain in one split.
- Duplicate raw hashes and duplicate artifact identifiers are reported.
- Optional extraction evidence supplies character/token counts, normalized text
  hash, and provision identifiers.
- Coverage is calculated only when the caller supplies the expected provision IDs.
  No denominator is invented.

## Result statuses
- `failed`: one or more error-level integrity or leakage findings.
- `passed_with_warnings`: no errors, but quality evidence, duplication, or coverage
  warnings remain.
- `passed`: no detected issues under the supplied evidence and thresholds.

## Limitations
The auditor does not read source bytes or independently reproduce text extraction.
Text metrics and provision IDs are caller-supplied evidence, not proof of legal
completeness or semantic correctness. A clean report is not a legal opinion, not
a legal-validity certificate, and not proof that the Czech legal corpus is complete.
Dataset export and model training remain disabled.
