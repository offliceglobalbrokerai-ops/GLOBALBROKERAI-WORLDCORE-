# Component Registry, Manifest and Runtime Contract

**ID:** META-RUNTIME-001  
**Version:** 1.0.0  
**Status:** Proposed extension to the existing metadata registry

## 1. Purpose

Specify a manifest format that can connect the conversational META catalogue to the current metadata-only ModuleRegistry and future capability router.

## 2. Design constraint

The current ModuleRegistry stores module_id, version, state and dependency identifiers. It does not currently implement the full manifest schema below. The proposed schema must be introduced incrementally and migrated without breaking current registration.

## 3. Manifest v1

```json
{
  "schema": "worldcore.module-manifest.v1",
  "module_id": "marketplace.search",
  "version": "1.0.0",
  "display_name": "Marketplace Search",
  "description": "Searches published marketplace listings.",
  "domain": "marketplace",
  "entrypoint_type": "host_registered",
  "lifecycle": "proposed",
  "dependencies": [
    {"module_id": "worldcore.identity", "version": "^1.0"}
  ],
  "capabilities": [
    {
      "name": "marketplace.listings.read",
      "scope": "tenant",
      "risk": "low"
    }
  ],
  "interfaces": {
    "provides": ["marketplace.search.v1"],
    "requires": ["identity.context.v1"]
  },
  "resources": {
    "timeout_ms": 10000,
    "max_concurrency": 4,
    "max_payload_bytes": 1048576
  },
  "data": {
    "classification": "confidential",
    "tenant_scoped": true
  },
  "operations": {
    "idempotency": "required",
    "retry": "bounded",
    "cancellation": true
  }
}
```

This is a proposed manifest example, not a currently accepted runtime input.

## 4. Validation pipeline

1. Parse against a known schema version.
2. Validate identifier and semantic version.
3. Reject duplicate capabilities and dependencies.
4. Resolve dependencies and version constraints.
5. Detect dependency cycles.
6. Validate capability names against a controlled vocabulary.
7. Validate data classification and tenant-scope declarations.
8. Enforce resource ceilings set by the host.
9. Verify interface compatibility.
10. Store a normalized manifest and its content digest.
11. Require explicit administrative approval before activation where policy requires it.

Manifest declarations are not proof of safe behavior. Runtime enforcement must be implemented independently.

## 5. Lifecycle model

PROPOSED -> VALIDATED -> REGISTERED -> ENABLED -> RUNNING -> STOPPING -> STOPPED.

Exceptional states: REJECTED, DISABLED, FAILED, QUARANTINED, DEPRECATED.

The current registry supports REGISTERED, ENABLED and DISABLED. The other states are target states and require a reviewed schema/API change.

## 6. Runtime types

### Host-registered trusted module
A Python object explicitly supplied by trusted host code. This matches the current PluginRuntime boundary. It executes inside the host process and must not be described as isolated from the host.

### Supervised worker
A separate process managed by WorkerSupervisor. Current worker IPC and process lifecycle do not constitute a complete arbitrary-code plugin sandbox. A future worker execution protocol requires explicit threat modeling.

### External provider adapter
A host-controlled client for a remote API. Credentials remain server-side, outbound destinations are allowlisted, and response data is treated as untrusted.

## 7. Version compatibility

Use semantic version constraints only after a real parser and resolver are selected. Do not compare version strings lexicographically. A breaking interface change requires a major version and migration path.

## 8. Manifest trust

For third-party distribution, require:
- publisher identity;
- immutable package digest;
- signature verification against a trusted publisher key;
- permission review;
- dependency and license review;
- vulnerability scanning;
- revocation and quarantine support.

A valid signature proves origin/integrity relative to a key, not that code is safe.

## 9. Acceptance criteria

- Invalid schema and duplicate identifiers are rejected.
- Unknown dependencies and cycles are rejected.
- A module cannot activate a capability absent from host policy.
- Runtime type determines the isolation claim.
- Version incompatibility is detected before activation.
- Manifest changes are audited and versioned.
