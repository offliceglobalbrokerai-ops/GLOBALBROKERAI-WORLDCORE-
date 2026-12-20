# CZ Legal Structure Importer X

## Input contract
Accepts UTF-8 JSON envelope `GLOBALBROKERAI-CZ-STRUCTURE-IMPORT` version `1.0.0`.
The envelope carries CZ jurisdiction, act/version IDs, version effective interval and a flat
array of nodes with stable source fragment IDs, parent IDs, node type, label, ordinal, exact
text, optional citation fragment and source excerpt.

## Safety and provenance
The exact input bytes must already exist in the local raw archive and match its SHA-256.
The source archive must be CZ and rights must be marked permitted. An explicit human approval
with reviewer, timestamp, schema identity and snapshot ID is mandatory. The importer validates
parent graph acyclicity, parent interval containment, sibling order and version interval bounds
before calling the append-only structure registry.

## Integration boundary
This component does not call e-Sbírka, infer its changing live API schema, or parse XML/PDF.
A separate reviewed adapter must map an official response into this normalized envelope.
The Ministry warns that fragment identifiers and data structures may change through
15 January 2027; production API integration is therefore not enabled here.

## Status
No real e-Sbírka snapshot or Czech law has been imported by this module. Successful import
means only that the supplied normalized structure passed technical checks and human approval.
It does not prove completeness, legal validity or legal effect.
