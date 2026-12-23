# WORLDCORE Colony Evolution Protocol

## Purpose

WORLDCORE is developed as a continuously expanding, versioned ecosystem of independently testable modules. The repository must support long-lived evolution without turning the kernel into a monolith or destabilizing proven components.

## Non-negotiable architecture rules

1. The kernel owns lifecycle coordination, identity boundaries, capability checks, audit contracts and module interfaces. It does not own every business domain.
2. Each domain module owns its own models, services, persistence adapters, API routes, tests and documentation.
3. Modules communicate through versioned contracts. Direct imports of another module's private implementation are forbidden.
4. Every module declares an owner, stable identifier, semantic version, maturity state, dependencies, capabilities, data classification and compatibility range.
5. A module is not production-ready merely because it is registered, listed in a catalogue or has an API route. Readiness requires implementation, security review, migration coverage and passing tests.
6. No module may silently gain permissions, execute arbitrary code, access another tenant's data or activate an external provider.
7. External services, cloud resources, payments and AI providers remain opt-in adapters. The local-first core must continue to work without them.
8. Existing stable interfaces are extended compatibly where possible. Breaking changes require a new contract version and a migration path.
9. GitHub Actions are not required. Verification is performed by the repository's local verification scripts and recorded in release evidence.
10. Generated code is reviewed and tested. No autonomous process may merge its own unreviewed changes or promote its own trust level.

## Colony structure

The following is the target organization. New directories are introduced when their first real implementation is ready; empty placeholder packages are not counted as completed work.

- `worldcore/kernel/` — lifecycle, contracts, capability policy and coordination
- `worldcore/identity/` — accounts, authentication, sessions and access control
- `worldcore/organizations/` — tenants, memberships, roles and workspaces
- `worldcore/storage/` — file metadata, object adapters, retention and ACL
- `worldcore/tasks/` — ownership, queues, leases, retries and execution records
- `worldcore/security/` — security policy, threat controls and audit
- `worldcore/agents/` — agent runtime contracts and orchestration
- `worldcore/omega/` — central coordination and policy reporting
- `worldcore/plugins/` — package metadata, trust, permissions and lifecycle
- `worldcore/personal/` — AI Personal X capabilities and consent
- `worldcore/business/` — business workflows and organization-owned records
- `worldcore/marketplace/` — provider discovery and offers
- `worldcore/commerce/` — orders, entitlements and payment-provider adapters
- `worldcore/localization/` — locale, currency, timezone and regional configuration
- `worldcore/education/` — learning paths and practical work records
- `worldcore/intelligence/` — provenance-aware data and analytics
- `worldcore/operations/` — health, diagnostics, backup and deployment controls

## Required module manifest

Every independently installable module must publish a manifest equivalent to:

```toml
module_id = "worldcore.example"
version = "0.1.0"
api_version = "1"
maturity = "experimental"
entrypoint = "worldcore.example:register"
dependencies = []
capabilities = []
data_classification = "internal"
```

The manifest is descriptive metadata, not permission to execute code. Capability grants are issued separately by the trusted policy layer.

## Module lifecycle

- proposed — scope and boundaries are recorded
- designed — contracts, threat model and acceptance criteria are reviewed
- implementing — code and tests are being added
- experimental — isolated tests pass; compatibility is not guaranteed
- stable — public contracts, migrations, security controls and regression tests pass
- deprecated — replacement and migration guidance are available
- retired — implementation is removed only after dependants are migrated

## Required delivery gates

For each module generation:

1. Define the user-facing outcome and explicit non-goals.
2. Inspect existing code and reuse current contracts instead of duplicating them.
3. Define data ownership, tenant boundary, authorization and failure behavior.
4. Implement the smallest complete vertical slice.
5. Add unit, API, migration, security and regression tests appropriate to the module.
6. Run compile, lint and targeted tests; run the full local suite before declaring a stable release.
7. Record exact commands, results, unresolved failures and environment details.
8. Commit the implementation and documentation together where practical.
9. Update the module catalogue and dependency map.
10. Start the next compatible generation only after recording the previous gate.

## Long-term evolution

The colony may grow for decades through new modules, adapters, generations and contract versions. Longevity is achieved through modular boundaries, reproducible migrations, documented decisions, compatibility tests and replaceable implementations—not by keeping obsolete code alive indefinitely.

A new generation must improve a measurable capability, reliability, security, performance or usability property. Duplicate modules with overlapping ownership are consolidated or explicitly separated by contract.

## Current development priority

The first active stabilization stream remains the existing identity-to-API path:

1. Resolve the `AuthRegister` attribute failures from their actual traceback and import path.
2. Resolve task API authentication failures without weakening account or tenant authorization.
3. Resolve storage API failures and ACL membership checks.
4. Add regression tests for each corrected contract.
5. Verify the complete local suite before promoting these modules.

This protocol does not claim that any listed future module is implemented. It defines how new colony generations are added and verified.
