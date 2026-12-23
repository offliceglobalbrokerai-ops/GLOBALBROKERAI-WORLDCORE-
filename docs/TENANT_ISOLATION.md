# Tenant isolation foundation

## Implemented in this milestone
- A deny-by-default tenant context resolver based on an authenticated account and an existing organization membership.
- SQLite task rows gain a nullable tenant_id column through an additive, idempotent schema upgrade.
- Organization-scoped task create, list, detail and execution endpoints filter records by the authorized organization.
- A task belonging to another organization is returned as not found rather than disclosed.

## Tenant task API
- POST /organizations/{organization_id}/tasks — member or higher.
- GET /organizations/{organization_id}/tasks — viewer or higher.
- GET /organizations/{organization_id}/tasks/{task_id} — viewer or higher.
- POST /organizations/{organization_id}/tasks/{task_id}/run — member or higher.

All endpoints require the account bearer session. Organization authorization is resolved on every request. The organization API path is exempt from the separate operator-token middleware because each endpoint independently checks the account session and organization membership.

## Migration and compatibility
Existing task rows receive tenant_id=NULL. They are legacy/unassigned records and are never included in an organization-scoped query. No automatic assignment is attempted because guessing ownership would risk cross-customer data exposure. The migration does not delete or rewrite existing task content.

## Remaining isolation work
Plugin manifests, package installation state, capability grants, exports outside Intelligence, backups and uploaded files still need tenant ownership and tenant-filtered access. PICO and Intelligence core services now have organization-scoped storage and routes, but still require full integration/security verification. Existing unscoped /tasks routes remain legacy local/operator routes and must not be exposed as a multi-customer public API until retired or separately protected. This milestone is not a claim of complete multi-tenant isolation or production security certification.


## PICO and Intelligence tenant data

PICO observations carry a nullable tenant_id. Organization-specific PICO APIs resolve account membership and filter ingestion, catalogue, history and deletion by organization. Legacy observations remain unassigned and are not exposed through tenant endpoints.

Intelligence records and graph links also carry tenant_id. Organization-specific APIs create and query only records assigned to that organization. Graph links require both endpoint records to belong to the same organization; cross-organization links are rejected.

Remaining unscoped Intelligence CSV import/export, discovery, matching, approvals, agent metadata and event history still require tenant scoping. Legacy global endpoints must not be exposed as multi-customer endpoints.


## Extended Intelligence tenant boundaries

Organization-scoped Intelligence now also covers deterministic discovery and matching, metadata-only agent registry, approval requests and decisions, event history, consent-gated CSV imports, source/import history and CSV export. Agent identifiers are namespaced per organization. Approval decisions attribute the authenticated account rather than trusting a client-supplied actor. Tenant CSV imports use an organization-specific source namespace and persist records with tenant_id.

Legacy global record, graph, agent, approval, event and CSV listing operations are restricted to unassigned legacy rows. This preserves local compatibility while preventing those endpoints from returning tenant-owned records. The legacy global write endpoints remain local/operator compatibility interfaces and must not be used as public multi-customer endpoints.


## Organization-scoped plugin metadata

Each organization now has a separate plugin declaration catalogue, declared capability list, explicit permission grants and audit history. Identical plugin IDs may exist independently in different organizations. Granting a capability is allowed only when the organization-owned manifest declares it. All organization plugin routes resolve an authenticated account and require organization membership; administration changes require admin role.

This is a metadata and authorization catalogue only. It does not install ZIP packages, alter the global PluginEngine, or execute plugin code. The existing process-wide plugin package manager and kernel grants remain operator/local facilities until package storage and runtime execution receive a reviewed tenant-aware design. A tenant metadata grant must never be treated as a process runtime grant.


## Package API and lifecycle

- POST `/organizations/{organization_id}/plugins/{plugin_id}/packages` accepts a base64-encoded ZIP and expected SHA-256; admin role required.
- GET the same path lists only that organization's installed versions; viewer role required.
- GET `.../{version}/health` performs a read-only manifest health check.
- DELETE `.../{version}` removes only the selected organization-owned version; admin role required.

The API package upload is bounded by the request model and decoded package limit. Installation requires a previously registered organization plugin declaration. The package's identifier, version and declared permissions must match that declaration. Package installation does not activate or execute the plugin.


## Personal task ownership boundary

The global personal task API now requires an authenticated account. Task records carry an immutable owner ID; personal list/read/run queries require that owner and explicitly exclude organization-owned rows. Organization task APIs require a valid organization membership and filter all task reads and claims by tenant ID. Existing ownerless legacy tasks remain unassigned and are not visible through personal APIs; they are not silently migrated to a person or company.

Regression coverage was added for cross-account task reads and execution. Tests have not yet been executed in the target local environment.


## Tenant plugin execution dispatch

Tenant plugin execution requests are persisted before dispatch and sent through the bounded Kernel Worker Pool and durable Execution Supervisor. Package archive, extracted tree, stored manifest and declared entrypoint are re-verified before dispatch. Kernel capabilities are namespaced per tenant/plugin; permission revocation and plugin removal are connected to active-execution cancellation. Execution records exposed through tenant APIs omit worker lease owner tokens.

An environment-configured launcher is not sufficient to enable execution. Production launchers must also be explicitly marked as operator-reviewed with `WORLDCORE_PLUGIN_SANDBOX_REVIEWED=true`. The app's tenant execution API uses the durable Kernel Worker Pool and Execution Supervisor; it exposes only sanitized execution records and rejects execution when the reviewed launcher is unavailable. This is an operator attestation, not automatic proof of OS isolation; kernel readiness continues to report OS enforcement as unverified until separately evidenced. Tests have been added but not executed.
