# CZ Legal Amendment Coverage Auditor X

## Purpose
Offline comparison of expected Czech amendment metadata with the local amendment graph and
transitional-provision register. It does not access the network or modify existing records.

## Expected amendment record
- `amending_act_id`: identifier of the amending act;
- `amended_act_id`: target act (must equal `target_act_id`);
- `relation_type`: sourced relationship label supported by the amendment graph;
- `published_on`, `effective_from`: source dates in ISO YYYY-MM-DD;
- `provision_references`: expected target provision references;
- `expected_transition_provision_ids`: optional existing transition-register record IDs;
- `metadata_verified`: human review flag, defaults false.

## Checks
- missing and unexpected amendment graph edges;
- publication/effective date mismatches;
- missing provision-level graph links;
- missing expected transitional-provision records;
- archive jurisdiction, rights status, SHA-256 metadata and bytes integrity;
- unreviewed source snapshot and expected metadata.

## Limitations
A clean report means only that local records match the caller-supplied snapshot for the checks
implemented. It does not prove that the snapshot is exhaustive, that every changed provision
was extracted, that a transition provision has been interpreted correctly, or that the legal
effect is valid. No missing relationship is inferred or auto-created.
