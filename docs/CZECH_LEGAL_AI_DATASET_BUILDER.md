# CZ Legal AI Dataset Builder X

## Purpose
Creates a deterministic, versioned candidate dataset manifest for Czech legal AI
training. It does not export source bytes, create a training corpus, run model
training, interpret licences, or certify legal validity.

## Inclusion gates
- Candidate must reference an existing Czech source snapshot manifest.
- The rights gate must return a persisted `eligible` decision for the requested purpose.
- Manifest and archived source bytes are re-verified after the rights decision.
- Rights policy verification remains an injected external responsibility; missing or
  failing policy verification is fail-closed in the rights gate.
- The caller must provide a stable `group_key` representing an act/document family.

## Leakage-resistant splits
All versions and artifacts sharing one `group_key` are assigned to the same split.
Assignment is deterministic from SHA-256(`split_seed + group_key`). Default ratios
are train 80%, validation 10%, evaluation 10%; the actual record counts may differ
because splitting occurs by group, not by individual record.

## Stored provenance
Each included item stores the source manifest ID, rights decision ID, source and
document identifiers, artifact identity, archive ID, raw and normalized hashes,
group key, split, and verification flags. Rejected candidates and reason codes are
preserved in the dataset manifest.

## Explicit limitations
- Candidate index only: `export_enabled=false` and `source_bytes_exported=false`.
- No model training, no legal interpretation, no automated licence inference.
- A rights-gate approval is an eligibility decision based on supplied evidence and
  an injected policy verifier; it is not a legal opinion or a blanket licence.
- Synthetic tests use fixture data only; they are not Czech legal source records.
