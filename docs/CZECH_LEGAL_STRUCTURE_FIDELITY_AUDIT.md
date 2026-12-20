# CZ Legal Structure Fidelity Auditor X

## Purpose
Compares an independently supplied normalized snapshot with the persisted
Czech legal provision structure for one act and one temporal version.

## Checks
- Missing and unexpected node identifiers.
- Exact parent, type, label, ordinal and text equality.
- Effective-from/effective-until interval equality.
- Citation fragment equality.
- Stored text SHA-256 consistency.
- Source-vs-registry traversal order differences.

## Input
A UTF-8 JSON byte snapshot conforming to
`GLOBALBROKERAI-CZ-STRUCTURE-IMPORT/1.0.0`. The caller must independently
retain and identify the original source archive and snapshot. The auditor
does not trust an import receipt as a substitute for the expected source.

## Output
A deterministic report with snapshot SHA-256, node counts, missing/extra IDs,
field-level hash differences, order mismatch IDs and issue count.

## Safety and limitations
- Read-only; no repairs or database writes.
- Restricted to CZ.
- A match means only that the supplied expected snapshot matches stored fields.
- It does not authenticate the expected source, re-read raw archive bytes,
  prove that the snapshot contains every legal provision, interpret legal
  effect, or certify legal validity or completeness.
- Source archive hash verification is explicitly reported as false because
  this auditor compares snapshot data with registry metadata only.

## Tests
Eight offline tests are provided; they have not been executed by this commit.
