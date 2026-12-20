# Legal Jurisdiction Relationship Graph X

## Purpose

This module stores an append-only, jurisdiction-scoped graph of legal entities and
their evidence-referenced relationships. It is a metadata and consistency layer,
not a legal research conclusion or legal decision engine.

## Stored records

### Nodes

Each node contains:
- jurisdiction identifier (country or ISO-style sub-jurisdiction code),
- entity type and canonical identifier,
- title,
- optional half-open validity interval `[valid_from, valid_until)`,
- source reference and SHA-256 of the supplied evidence excerpt,
- reviewer identity and timezone-aware review timestamp,
- recorded timestamp.

### Edges

Each edge contains:
- source and target jurisdiction identifiers,
- source and target canonical entity identifiers,
- typed relationship,
- optional validity interval,
- source reference and evidence-excerpt SHA-256,
- reviewer identity and review timestamp.

Cross-jurisdiction edges require explicit opt-in. This records that the relationship
crosses jurisdiction boundaries; it does not establish that the legal relationship
is valid or applicable.

## Consistency checks

The graph rejects malformed identifiers, unsupported node/relation types, invalid
dates, conflicting duplicate IDs, conflicting duplicate evidence, and cycles for
selected lineage relationships (`amends`, `partially_amends`, `replaces`,
`derives_from`).

The audit reports unresolved source/target nodes, cross-jurisdiction edges requiring
review, and edge intervals outside the validity interval of a known endpoint.

## Explicit limitations

- Source references and excerpt hashes provide provenance metadata, not source
  authentication or proof that the excerpt is complete.
- The graph does not automatically import e-Sbírka, court, EU, or treaty records.
- Missing targets are reported, not silently fabricated.
- No legal effect, legal interpretation, applicability, or compliance conclusion
  is produced.
- `legal_relationships_verified`, `legal_effect_verified`, and
  `legal_coverage_complete` remain false until separately evidenced and reviewed.
- No actual Czech legal dataset is loaded by the fixture tests.

## Local verification

Test file: `tests/test_legal_jurisdiction_relationship_graph.py`.

The tests cover node/edge registration, idempotency, evidence conflicts, unresolved
targets, cross-jurisdiction gating, cycle rejection, temporal scope, and explicit
coverage limitations. The tests have been authored but are not yet reported as run.
