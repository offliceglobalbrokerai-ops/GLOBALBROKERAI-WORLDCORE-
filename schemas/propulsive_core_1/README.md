# CORE 1 Shared Contract Schemas

Status: BOOTSTRAP — NOT GATE-VERIFIED  
Dialect: JSON Schema Draft 2020-12  
Registry version: 1.0.0

This directory contains a shared primitive schema and eleven cross-module contract schemas for CORE 1 A1–A10.

## Files
- common.schema.json: shared identifiers, timestamps, actor, classification, references and metadata primitives.
- registry.schema.json: machine-readable contract ownership and lifecycle manifest schema.
- registry.json: current contract registry; all entries remain proposed.
- global_request_envelope.schema.json
- task_execution_contract.schema.json
- context_reference_contract.schema.json
- workflow_run_contract.schema.json
- model_invocation_contract.schema.json
- tool_action_contract.schema.json
- validation_attestation_contract.schema.json
- event_envelope.schema.json
- resource_budget_contract.schema.json
- policy_decision_contract.schema.json
- error_recovery_contract.schema.json

## Initial validator implementation

The repository now contains an initial offline structural validator:
- worldcore/contracts/loader.py
- worldcore/contracts/schema_validator.py
- worldcore/contracts/cli.py
- tests/contracts/test_contract_schema_validator.py

Proposed local invocation:
python -m worldcore.contracts.cli --bundle schemas/propulsive_core_1 --contract global_request_envelope --input path/to/request.json

The implementation loads the local registry, rejects duplicate JSON keys and non-finite numbers, pins a deterministic schema-bundle digest, checks Draft 2020-12 schemas, enables format checking and disables remote reference retrieval. The test suite includes minimal positive instances for all eleven contracts and negative cases.

**Important:** these source and test files have been committed but have not yet been executed in the target local environment. Their behavior is not yet verified. The current validator performs structural JSON Schema validation only. It does not authenticate actors, enforce tenant permissions, resolve domain references, evaluate policies, verify external actions or authorize release.

## Rules
1. The registry status is bootstrap and each contract is proposed until validated against implementation and tests.
2. The example domain schemas.globalbrokerai.example is a reserved placeholder, not a production schema hosting service. Replace it with a controlled canonical URI before external publication.
3. Schema references are intended to resolve from the pinned local schema bundle; the validator must not fetch remote references.
4. Unknown fields are rejected by default. Schema extension requires an explicit reviewed version change.
5. A schema-valid request is not automatically authorized. A4 must enforce authorization at the point of use.
6. Client-supplied actor, tenant and workspace fields are never authoritative; the server must bind them to authenticated identity.
7. JSON Schema format validation must be explicitly enabled by validators.
8. Cross-field and cross-record invariants require semantic validators and tests; JSON Schema alone is insufficient.
9. Do not mark any contract validated until positive, negative, compatibility, security and integration tests have actually run.
10. No credentials, access tokens or raw secrets belong in these contracts.

## Compatibility
Use additive optional fields only within a compatible minor revision. Removing or changing the meaning/type of a field, changing a required field, or tightening an existing accepted domain in a breaking way requires a new major contract version and migration plan. Producers and consumers must declare supported versions.

## Validation gate
A contract can advance from proposed only when:
- JSON parses and validates against Draft 2020-12 meta-schema;
- all local references resolve;
- positive and negative fixtures pass;
- semantic invariants pass;
- compatibility tests pass against supported consumer versions;
- security and tenant-isolation tests pass;
- owners and consumers are recorded;
- the exact tested schema bundle hash is recorded in a quality report.

This directory is a bootstrap schema bundle. No production readiness or successful test execution is claimed.
