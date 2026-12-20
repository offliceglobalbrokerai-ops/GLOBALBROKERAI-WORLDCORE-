# Temporal legal register

This module implements the first normalized temporal layer of the legal graph:
- legal acts with official identifier, jurisdiction, status, publication date and source;
- provision identities and versioned exact text;
- explicit source-backed relations such as `amends`;
- lookup of the provision text valid on a requested date.

## Time model
Provision validity is represented as a half-open interval `[valid_from, valid_to)`.
The start date is included and the end date is excluded. A null end date means no end
date is currently recorded. The system never derives publication, validity or effective
dates from an act number or from a neighbouring record.

A source connector must map official source fields into this API and preserve the original
payload, source URI and snapshot hash. If a date or relationship is absent or ambiguous,
it must remain unresolved and must not be fabricated.

## Scope boundary
This is not yet a full e-Sbírka mapper. It does not automatically interpret every
JSON-LD vocabulary, reconstruct amendment instructions, determine repeal effects,
calculate legal deadlines, or guarantee complete historical coverage. Those require
source-specific mapping rules and reconciliation against official datasets.
