# Component Registry Standard

**ID:** META-REG-001  
**Version:** 1.0.0  
**Status:** Proposed schema and governance

## 1. Purpose

The component registry is the authoritative catalogue for architectural components, their owners, interfaces, dependencies, lifecycle and evidence. It prevents duplicate implementations and makes the proposed META catalogue implementable in controlled increments.

## 2. Identifier model

Use stable opaque component IDs such as `cmp_<uuid>` for machine identity. Keep human-readable catalogue references such as `META-001.19` and component sequence numbers as labels, not database primary keys.

A sequence number must never be recycled. If an entry is merged or retired, retain its history and redirect to the surviving component.

The previously discussed 499 entries are provisional catalogue references. They must be reconciled against actual component definitions before a canonical count is published.

## 3. Required manifest

Each component record includes:
- component_id;
- catalogue_ref and domain;
- name and concise responsibility;
- owning team or maintainer;
- lifecycle state;
- semantic version;
- provided and required interfaces;
- dependencies and dependency type;
- data classification;
- required authorization scopes;
- tenant isolation requirement;
- resource limits and timeout;
- idempotency and retry behavior;
- audit and observability requirements;
- acceptance criteria and test references;
- monetization/entitlement reference, if applicable;
- deprecation and migration information.

Example:

```json
{
  "schema": "worldcore.component.v1",
  "component_id": "cmp_00000000-0000-4000-8000-000000000001",
  "catalogue_ref": "META-001.19",
  "name": "Marketplace Search",
  "domain": "marketplace",
  "version": "1.0.0",
  "owner": "marketplace-domain",
  "lifecycle": "PROPOSED",
  "interfaces": {
    "provides": ["marketplace.search.v1"],
    "requires": ["identity.authorize.v1", "data.query.v1"]
  },
  "dependencies": [
    {"ref": "META-007", "type": "REQUIRES"},
    {"ref": "META-001.16", "type": "REQUIRES"}
  ],
  "security": {
    "default_access": "DENY",
    "tenant_scoped": true,
    "audit_required": true
  },
  "operations": {
    "timeout_ms": 10000,
    "idempotency": "required",
    "retry": "bounded"
  },
  "quality": {
    "acceptance_criteria": [],
    "test_refs": [],
    "verification_evidence": []
  }
}
```

The example is illustrative and is not a registered or implemented component.

## 4. Lifecycle

- PROPOSED — concept exists.
- DESIGNED — boundaries, contracts and acceptance criteria are defined.
- IMPLEMENTED — code is present.
- TESTED — required automated tests passed in a recorded run.
- VERIFIED — behavior was checked against acceptance criteria.
- APPROVED — authorized release approval exists.
- ACTIVE — enabled in a supported environment.
- DEPRECATED — replacement and sunset plan exist.
- RETIRED — disabled and migration/retention duties are complete.
- BLOCKED — progress is prevented by a documented dependency or risk.

Lifecycle transitions require evidence. A documentation commit does not change a component to IMPLEMENTED.

## 5. Dependency types

- REQUIRES — required for normal operation.
- OPTIONAL — enhancement, not a hard dependency.
- PROVIDES — published capability.
- EVENT_PRODUCER — emits a versioned event.
- EVENT_CONSUMER — consumes a versioned event.
- DATA_REFERENCE — accesses another domain's data through a published contract.

Reject dependency cycles unless they are explicitly represented as asynchronous, bounded workflows with no synchronous circular call chain.

## 6. Duplicate detection

Review potential overlap by:
1. business responsibility;
2. input/output contract;
3. data ownership;
4. authorization boundary;
5. operational behavior;
6. lifecycle and maintainer.

Similar names do not prove duplication. For example, global search, marketplace search and opportunity discovery may share indexing infrastructure while retaining separate domain policies and result types.

## 7. Review gates

Before a component is approved for implementation:
- confirm one accountable owner;
- define its boundary and non-goals;
- identify existing reusable code;
- publish input/output contracts;
- identify data classification and permissions;
- define failure and retry semantics;
- define measurable acceptance criteria;
- estimate resource and external-service cost;
- identify migration and rollback requirements.

## 8. Registry quality metrics

Track:
- percentage with an owner;
- percentage with published contracts;
- percentage with acceptance criteria;
- number of unresolved duplicate candidates;
- number of cyclic dependencies;
- number of components without test evidence;
- number of deprecated components without migration plans.

Do not use the raw number of catalogue entries as a quality or valuation metric.
