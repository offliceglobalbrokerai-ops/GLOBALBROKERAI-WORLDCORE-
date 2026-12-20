# Court Procedure Graph X

## Purpose
Provide a persistent, evidence-backed graph connecting separate court decision records and their procedural events. This is the implementation layer beneath the appeal and review coverage specification.

## Data model
- `decision_nodes`: immutable decision identities with jurisdiction, court, source trace, source URI, document SHA-256, verification status and optional source-established case ID.
- `procedure_edges`: directed, typed relationships between two existing decisions, each with its own source trace, evidence locator, evidence status and optional date.
- `procedure_events`: dated or undated sourced procedural events attached to a decision, including filing, appeal admission/rejection/withdrawal, appellate decision, cassation, remand, retrial, reopening, execution and finality.

## Integrity rules
1. Both endpoints must exist before a relationship is recorded.
2. A decision ID, edge ID or event ID cannot be silently overwritten with conflicting content.
3. Duplicate imports are idempotent only when the complete stored record matches.
4. SHA-256 values must be exactly 64 hexadecimal characters.
5. Evidence status and relation/event type are controlled vocabularies.
6. The engine does not infer that records belong to one case from similar names or docket numbers.
7. Case IDs are accepted only when assigned by a source reconciliation process; the graph does not generate case identity.
8. The engine does not determine appeal admissibility, legal deadlines, remedy availability, finality or completeness.

## Local tests
Run without GitHub Actions: `python -m pytest tests/test_court_procedure_graph.py -q`.

## Current data status
- Graph engine and synthetic tests: committed in this change.
- Synthetic test fixtures are not real court decisions.
- Real decision nodes, appeal links and procedural events imported by this change: 0.
- Test execution: not performed in this GitHub operation.
- Complete Czech or historical court coverage: not established.
