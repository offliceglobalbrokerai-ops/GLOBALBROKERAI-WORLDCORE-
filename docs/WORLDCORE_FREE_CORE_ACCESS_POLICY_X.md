# WORLDCORE FREE CORE ACCESS POLICY X

## Purpose

Provide a small, fail-closed feature access policy for the permanently free WORLD CORE X core.

## Implemented

- Reads the authoritative `worldcore.free` offering from the product catalogue.
- Refuses to initialize if the offering is missing, unavailable, not free, or not marked permanently free.
- Allows only feature identifiers explicitly listed in the Free Core catalogue.
- Denies unknown and non-Free-Core features by default.
- Exposes a deterministic decision, a strict `require_access` guard, and a diagnostic snapshot.
- Contains no payment, subscription, remote licence, network, or action-execution dependency.

## Important boundaries

- This module is an application-level policy helper. It does not automatically intercept every API, UI route, plugin, or backend operation; callers must enforce it at each relevant boundary.
- It does not provide authentication, authorization for user data, tenant isolation, sandboxing, or tamper-proof enforcement.
- The catalogue allowlist is the source of truth. Adding a feature to Free Core requires an intentional catalogue change and corresponding tests.
- CI tests verify the policy code, not a deployed production environment.
- Free Core guarantees apply to the features currently listed in the catalogue; they do not imply that every planned product feature is already implemented.

## Verification

Run:

```bash
python -m pytest -q tests/test_free_core_policy.py
```

## Read-only API surface

The API exposes `GET /free-core/status` as a public, read-only status endpoint. It reports the catalogue-backed Free Core feature allowlist and confirms that billing, remote licensing, and payment are not prerequisites. The route has no mutating HTTP method and is intentionally exempt from bearer-token middleware so users can inspect Free Core availability. This endpoint does not grant access to tenant data or bypass authentication on other routes.


## Free Core plugin runtime boundary

Tenant-scoped plugin execution requires the catalogue feature `execution.hosted_runtime`. That feature is not in the permanent Free Core allowlist, so the application wires `FreeCoreAccessPolicy` directly into `TenantPluginRuntimePolicy` and denies tenant plugin execution before package lookup or process launch. Local kernel/plugin metadata management is not changed by this runtime gate. Enabling this feature is outside the Free-only implementation scope. The external sandbox launcher remains a separate operator responsibility and is not supplied by this policy.
