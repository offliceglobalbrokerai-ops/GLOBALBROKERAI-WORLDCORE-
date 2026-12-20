# CZ Legal XML Structure Adapter X

## Purpose
Converts the project's explicitly versioned XML interchange format
`GLOBALBROKERAI-CZ-STRUCTURE-XML/1.0.0` into the normalized JSON contract
consumed by `CzechLegalStructureImporter`.

This is not an implementation of the live e-Sbírka XML schema. No undocumented
e-Sbírka element names, endpoints, or attributes are assumed.

## Interchange contract
- Root: `legal-structure`
- Required root attributes: `format-id`, `format-version`, `schema-id`,
  `schema-version`, `jurisdiction-id`, `act-id`, `version-id`,
  `effective-from`; optional `effective-until`.
- Root contains one or more `node` elements.
- Node attributes: `id`, `type`, `label`, `ordinal`, `source-excerpt`;
  optional `effective-from`, `effective-until`, `citation-fragment`.
- Each node has exactly one `text` child and may contain nested `node` children.
- Dates are canonical ISO dates; jurisdiction is CZ; DTD/entity declarations are rejected.
- Bounds: 50 MiB XML, 100,000 nodes, hierarchy depth 256.

## Provenance and workflow
1. Archive the original XML bytes as a separate immutable raw artifact.
2. Convert using `convert_with_provenance`; retain both SHA-256 values.
3. Archive the normalized JSON output as a derived artifact, linked to the original XML archive ID and hash in the caller's provenance record.
4. Submit normalized JSON to `CzechLegalStructureImporter` with its explicit human review.
5. Keep the original fragment identifiers and source excerpts; unknown live source formats must be rejected, not guessed.

## Guarantees and limits
- Deterministic normalized JSON serialization.
- Preserves hierarchy, IDs, labels, ordinals, text, dates, source excerpts and citation fragments.
- Rejects malformed XML, unsupported format versions, DTD/entity declarations, unexpected child elements, and invalid bounds.
- Does not fetch e-Sbírka, authenticate a source, grant data rights, verify legal meaning, or certify completeness or legal effect.
- Compatibility with the live e-Sbírka XML schema remains false until the official schema is inspected and covered by fixtures and tests.

## Tests
Eight offline tests are provided. They have not been executed as part of this write.
