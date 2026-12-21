# CORE 1 Shared Contract Schemas

Status: BOOTSTRAP — NOT GATE-VERIFIED  
Dialect: JSON Schema Draft 2020-12  
Registry version: 1.0.0

This directory contains a shared primitive schema and eleven cross-module contract schemas for CORE 1 A1–A10.

## Files
- `common.schema.json`: shared identifiers, timestamps, actor, classification, references and metadata primitives.
- `registry.schema.json`: machine-readable contract ownership and lifecycle manifest.
- `global_request_envelope.schema.json`
- `task_execution_contract.schema.json`
- `context_reference_contract.schema.json`
- `workflow_run_contract.schema.json`
- `model_invocation_contract.schema.json`
- `tool_action_contract.schema.json`
- `validation_attestation_contract.schema.json`
- `event_envelope.schema.json`
- `resource_budget_contract.schema.json`
- `policy_decision_contract.schema.json`
- `error_recovery_contract.schema.json`

## Rules
1. The registry status is bootstrap and each contract is proposed until validated against implementation and tests.
2. The example domain `schemas.globalbrokerai.example` is a reserved placeholder, not a production schema hosting service. Replace it with a controlled canonical URI before external publication.
3. All references are local relative references so the schema bundle can be validated offline.
4. Unknown fields are rejected by default. Schema extension requires an explicit reviewed version change.
5. A schema-valid request is not automatically authorized. A4 must enforce authorization at the point of use.
6. Client-supplied actor, tenant and workspace fields are never authoritative; the server must bind them to authenticated identity.
7. JSON Schema `format` validation must be explicitly enabled by validators.
8. Cross-field and cross-record invariants require semantic validators and tests; JSON Schema alone is insufficient.
9. Do not mark any contract validated until positive, negative, compatibility, security and integration tests have actually run.
10. No credentials, access tokens or raw secrets belong in these contracts.

## Compatibility
Use additive optional fields only within a compatible minor revision. Removing or changing the meaning/type of a field, changing a required field, or tightening an existing accepted domain in a breaking way requires a new major contract version and migration plan. Producers and consumers must declare supported versions.

## Validation gate
A contract can advance from proposed only when:
- JSON parses and validates against Draft 2020-12;
- all local references resolve;
- positive and negative fixtures pass;
- semantic invariants pass;
- compatibility tests pass against supported consumer versions;
- security and tenant-isolation tests pass;
- owners and consumers are recorded;
- the exact tested schema bundle hash is recorded in a quality report.

This directory is a documentation/schema bootstrap. No implementation, validator run, test pass or production readiness is claimed by its presence.
