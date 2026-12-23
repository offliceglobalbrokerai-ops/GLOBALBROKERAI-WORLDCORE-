# GLOBALBROKERAI Kernel Core — Standalone Product

## Product scope

This package provides a standalone product shell around the existing `worldcore/kernel` implementation:

- Multi-panel Tkinter desktop control center.
- Authenticated local HTTP status API with an explicit role policy.
- JSON command-line inspection.
- Linux and Windows PyInstaller build scripts.
- Shared read-only status facade.

## Desktop control center

Run:

    python -m worldcore.kernel_product.desktop

The desktop application contains these panels:

| Panel | Current capability |
|---|---|
| Overview | Component totals, product state, execution and sandbox readiness flags |
| Components | Search, select, and inspect discovered kernel source components |
| Runtime | Read-only module, capability-grant, execution-record, and database inventory |
| Workers | Read-only persisted execution inventory with status filters, safe selected-record detail, persisted total and recent queued/running/failed counters, plus explicit live-runtime, capacity, and sandbox indicators; shows priority, heartbeat, lease expiry, lease validity (valid/expired/unknown), and error code while excluding sensitive tenant/request/lease data |
| Security | Explicit security readiness and locked high-risk controls |
| Diagnostics | Python/platform information and component file checks |
| Audit & Events | Honest availability status; does not invent events when no verified event source is connected |
| Configuration | Read-only view of current product boundaries |
| Identity & Tenants | Local sign-in, session status, workspace listing, owner-only workspace/member/role/module-grant administration |

The toolbar supports manual refresh, configurable automatic refresh (off / 5 / 15 / 30 seconds), copying the current status report, and exporting the status plus database snapshot to a user-selected JSON file. The refresh timer is cancelled when the window closes. The runtime, audit, and configuration panels read the existing SQLite store using SQLite read-only mode. The database is never initialized or migrated by this inspector. Set `WORLDCORE_KERNEL_DB` to select a database file; the default is `data/worldcore.db` relative to the process working directory. The Workers panel labels persisted execution counts separately from live runtime state: it does not infer a running worker pool or worker capacity from SQLite records. When the user has an active identity session, the desktop optionally queries `GET /api/kernel/workers/runtime` using that bearer session against `http://127.0.0.1:8765`; `WORLDCORE_KERNEL_API_URL` may select another loopback URL, but non-loopback hosts and non-HTTP schemes are rejected. Only tenant-scoped queue counters, bounded worker capacity, runtime connection state, and sandbox configured/verified flags are retained for display; tenant identifiers and other response fields are discarded. Without a valid session or reachable local API, the panel explicitly shows the runtime as not connected.

## Identity and role authorization

The new `worldcore.kernel_product.authorization` policy evaluates an authenticated `Principal` using an explicit role-to-permission matrix:

| Role | Intended authority |
|---|---|
| `viewer` | Read status and components; module inventory requires explicit module grants, while worker/audit reads require an assigned tenant |
| `operator` | Viewer permissions plus tenant-scoped cancellation of queued/running tasks, subject to a per-module `operate` grant and a live-session audit record |
| `security_admin` | Read permissions plus policy, credential, and sandbox administration permissions; module access still requires an explicit grant |
| `owner` | Explicit full product permissions, including user and role administration |

Unknown roles, unknown permissions, malformed identities, and tenant-scope mismatches fail closed. Tenant-scoped checks require an explicit matching tenant ID; there is no implicit cross-tenant access. The policy module does not authenticate users, create sessions, or grant operating-system permissions. Module inventory visibility is separately filtered by explicit per-user module grants; `read`, `operate`, and `admin` grants are hierarchical and bound to the user's current workspace. Changing workspace revokes the user's existing module grants. Only a live owner session can issue module grants.

The HTTP API has two deliberately separate authentication surfaces. The legacy `/api/kernel/status` endpoint still uses one locally configured bearer credential, resolved to one actor and role from process environment settings:

- `WORLDCORE_KERNEL_API_TOKEN`: required secret, at least 32 UTF-8 bytes.
- `WORLDCORE_KERNEL_API_ACTOR_ID`: optional actor identifier; defaults to `local-api`.
- `WORLDCORE_KERNEL_API_ROLE`: optional role; defaults to `viewer`.
- `WORLDCORE_KERNEL_API_TENANT_ID`: optional tenant scope.

The legacy status API validates actor and role configuration and applies `kernel.status.read` before returning inventory. The newer `/api/identity/*` routes use individual account sessions described below. The legacy token is not an individual user identity and must not be used as a substitute for audited account administration.

## Credential primitives

The standalone package includes `worldcore.kernel_product.credentials`:

- Passwords are hashed with scrypt using a fresh random salt and fixed, bounded work parameters.
- Password verification rejects malformed or unsupported hash parameters rather than accepting caller-selected expensive settings.
- API tokens can be generated with the operating system's cryptographic random source and stored as SHA-256 digests; this is appropriate only for high-entropy generated tokens, not human passwords.
- Digest verification uses constant-time comparison.

These primitives are integrated into the local identity store described below. The identity API is still a local-first initial implementation, not a complete hosted identity provider or externally reviewed authentication service.

## Local identity and account security

The local identity service is stored separately from the kernel runtime database. Set `WORLDCORE_IDENTITY_DB` to choose its SQLite file; the default is `data/kernel_identity.sqlite3`. The service creates the schema on first use and attempts to restrict the database file to owner read/write permissions on POSIX systems.

Implemented account and session features:

- Public local account registration creates the least-privileged `viewer` role. Registration cannot choose a role or tenant.
- Passwords are stored as salted scrypt hashes. Failed password attempts trigger a 15-minute account lock after five consecutive failures.
- Login issues a cryptographically random bearer token. Only its SHA-256 digest is persisted. Sessions expire after 12 hours; users can log out, inspect their own session metadata, revoke other sessions while preserving the current session, or have all sessions revoked after password recovery.
- Recovery uses one-time high-entropy recovery codes. Codes are shown once, stored only as digests, and password recovery invalidates every active session.
- MFA uses RFC 6238 TOTP. The shared secret is encrypted with Fernet and requires `WORLDCORE_IDENTITY_ENCRYPTION_KEY` to contain a valid Fernet key. Enrollment returns a provisioning URI for an authenticator app. Replayed TOTP counters are rejected.
- Account, login, session, recovery, MFA, role-change, tenant membership, and module-grant events are written to a hash-linked audit table. SQLite triggers reject ordinary update/delete operations on audit rows. The verifier detects changes to the recorded chain; this is not an external immutable archive and cannot protect against an attacker who can replace the entire database or schema.

### First owner setup

Set a one-time high-entropy `WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN` (at least 32 bytes) in the local server environment. Call `POST /api/identity/bootstrap-owner` with the email, a password of at least 12 UTF-8 bytes, and that token. Bootstrap is permanently consumed by the first successful owner creation and remains closed even if that owner is later demoted; ordinary viewer registrations do not consume it. The consumed marker is stored transactionally in the identity database and migrated for existing databases that already contain an owner. The token must be kept secret and removed from the environment after the owner has been created. There is no public role escalation: role changes require a live owner session and are audited.

### Identity API

- `POST /api/identity/register`
- `POST /api/identity/bootstrap-owner` (one time, bootstrap secret required)
- `POST /api/identity/login` (TOTP required when MFA is enabled)
- `POST /api/identity/logout`
- `GET /api/identity/sessions` (own session metadata only)
- `POST /api/identity/sessions/revoke-others` (preserves the current session)
- `GET /api/identity/me`
- `POST /api/identity/recovery/codes` (authenticated; codes are returned once)
- `POST /api/identity/recovery/reset` (one-time code; revokes sessions)
- `POST /api/identity/mfa/enroll` and `POST /api/identity/mfa/confirm`
- `PUT /api/identity/users/{user_id}/role` (live owner session only)
- `GET /api/identity/audit` (global identity audit view; owner session only)
- `GET /api/kernel/modules` and `GET /api/kernel/modules/{module_id}` (module inventory filtered by explicit user grants)
- `GET /api/kernel/workers` and `GET /api/kernel/audit` (tenant-scoped; fail closed if tenant isolation cannot be established)
- `GET /api/kernel/workers/queue` (tenant-only bounded queue counters; requires a configured worker pool)
- `GET /api/kernel/workers/runtime` (tenant-safe runtime readiness, current tenant queue, sandbox configured/verified flags, and explicit disabled-capability flags)
- `POST /api/kernel/workers/{execution_id}/cancel` (operator/owner only, matching tenant, explicit module `operate` grant, live session, and durable identity audit before cancellation)
- `GET /api/identity/module-access` (current user's module grants)
- `PUT /api/identity/users/{user_id}/modules/{module_id}` (owner-only module grant)
- `GET /api/tenants` (owner sees all workspaces; other users see only their own)
- `POST /api/tenants` (owner-only workspace creation)
- `PUT /api/tenants/members/{user_id}` (owner-only membership assignment/removal)

The HTTP service remains loopback-only. The `/api/kernel/status` endpoint accepts an individual account session when the identity database exists, and retains the separate environment-configured local bearer token as a backward-compatible local fallback. Status summaries are tenant-scoped: worker records are filtered by `kernel_executions.tenant_id`; tenant audit views require an explicit `tenant_id` column or a `tenant_id` property inside the hash-linked audit payload. Records without a tenant key are not exposed through tenant endpoints. Partial tenant audit views are not presented as a verified complete hash chain. The desktop identity panel uses the same local identity database, keeps its session token in process memory, and exposes workspace and module-grant management only to the owner. User deletion, email delivery for recovery, MFA disable/recovery workflow, password change while logged in, invitations/multiple workspace memberships, and an external hardware-backed key store are not yet implemented. Protect the identity database and Fernet key with OS-level access controls and encrypted backups.

## Safety boundary

This desktop application remains an inspection and reporting interface, not a privileged kernel administrator. The HTTP API exposes a narrow, audited cancellation operation for already-dispatched tasks; it does not expose general worker or kernel administration. The following capabilities remain unavailable:

- Submitting new plugin executions through a public API, administratively starting/stopping workers, or changing worker capacity; the Workers desktop panel remains observational. The server closes its own bounded worker pool during graceful process shutdown and cancels work that has not started.
- The standalone server CLI composes the existing Kernel, gateway, durable supervisor, identity membership adapter, and bounded worker pool at startup. Embedded ASGI deployments must inject the same runtime with `configure_worker_runtime` or the existing pool with `configure_worker_pool`; worker control routes return 503 until configured. The API does not construct or certify an OS sandbox.
- Installing, enabling, disabling, or mutating modules.
- Changing security policy, permissions, credentials, or runtime configuration.
- Remote administration or network exposure.
- Claiming that sandbox isolation, audit integrity, or production health has been independently verified.

The cancellation endpoint checks the authenticated role and tenant, confirms the live dispatch record belongs to that tenant, and requires an explicit `operate` grant for the execution's module. The identity audit writer revalidates the live session, current tenant, role, and module grant inside the same SQLite write transaction that appends the hash-linked event; only after that commit does the API ask the existing pool to cancel the task. The pool rechecks task identity and tenant under its lock; queued work is cancelled through its `Future`, while active work is signalled through the existing supervisor. Queue counters are sampled per tenant and do not expose other tenants' counts. Cancellation is a request for active processes, not proof that the OS process has already exited.

Disabled controls are intentional. They must not be enabled by UI changes alone. Before adding execution-submission or other kernel-mutating controls, extend tenant-aware authorization to every new resource endpoint, connect kernel actions to the identity audit chain, add transaction boundaries and concurrency/race protection, define recovery behavior, and independently review OS-level sandbox enforcement. UI state must never be treated as the security authority.

## Local API and CLI

    python -m worldcore.kernel_product.cli status
    export WORLDCORE_KERNEL_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export WORLDCORE_KERNEL_API_ROLE=viewer
    python -m worldcore.kernel_product.server --host 127.0.0.1 --port 8765

The HTTP interface requires FastAPI and Uvicorn. The status endpoint accepts a valid individual identity session, or the backward-compatible bearer token configured through `WORLDCORE_KERNEL_API_TOKEN`; legacy tokens shorter than 32 UTF-8 bytes are rejected. Send it in the `Authorization: Bearer <token>` header. The token is read from the process environment and is never accepted in a URL or query parameter. Missing or invalid authentication fails closed.

The minimal `/health` liveness endpoint remains public and does not return kernel inventory. Open `http://127.0.0.1:8765/api/kernel/status` with the authorization header for the JSON report.

## Network safety

The status server is loopback-only. Remote binding is rejected. Bearer authentication does not make this initial server suitable for remote exposure; do not expose it to a network.

## Packaging

Build on the target operating system:

    bash scripts/kernel_product/build_desktop.sh

Windows PowerShell:

    .\\scripts\\kernel_product\\build_desktop.ps1

The scripts are build recipes; they are not evidence that executable installers have already been built or signed. Tk support must be present in the Python installation used for the build.

## Product maturity

The control center is an expanded functional inspection GUI, not a finished commercial administration product. Remaining release gates include:

1. Verify the GUI and backend tests on supported Windows and Linux versions.
2. Harden the initial local identity service with email verification, password-change and MFA recovery workflows, invitations/multiple workspace memberships, and independent authentication/security review.
3. Extend tenant authorization to future event and resource endpoints; current worker reads are tenant-key filtered, while audit reads require a tenant key in the row or signed payload.
4. Validate server startup and graceful worker-pool shutdown against supported Windows/Linux deployments and the operator-supplied sandbox launcher. Embedded ASGI deployments must call `configure_worker_runtime` or inject the existing pool with `configure_worker_pool`; otherwise queue and cancellation API routes return 503. The desktop Workers panel remains read-only. Legacy execution tables without newer priority/heartbeat columns are displayed with explicit empty/default values.
5. Extend transactional configuration and remaining lifecycle operations with durable audit and recovery. The current HTTP control surface is intentionally limited to cancellation requests; it does not start executions, stop the pool, or prove that an external process has exited.
6. Prove sandbox isolation independently before enabling execution.
7. Build, test, sign, and document platform-specific installers and upgrade/rollback.
8. Complete accessibility, localization, threat modeling, and independent security review.

## CI

Validation is intended to run locally. No GitHub Actions workflow is added.


### Desktop worker cancellation control

The Workers panel exposes a `Request cancel` action for a selected queued or running
execution. The desktop client sends an authenticated POST only to the configured
loopback Kernel API. It rejects non-loopback URLs and redirects, bounds the response,
and accepts only a response matching the requested execution ID and the
`cancellation_requested` status.

The server remains the authority: it checks the live identity session, tenant scope,
worker-control authorization, and module `operate` grant, then records the cancellation
request in the security audit before asking the worker pool to cancel. A successful
API response means the request was accepted; it is not proof that an already-running
operating-system process has terminated. The UI refreshes the inventory and reports
that distinction explicitly.


### Worker admission control

The bounded worker pool can pause or resume admission of new submissions for one
tenant without affecting other tenants or stopping, cancelling, or deleting already
queued or running work. A closed pool
cannot be resumed. The loopback API exposes this limited operation through
`PUT /api/kernel/workers/admission`; only a live workspace-owner session is
accepted, and the identity store rechecks the current owner role and tenant in
the same transaction that appends the hash-linked audit event. If audit storage
is unavailable, the pool state is not changed.

The desktop Workers panel exposes Pause intake and Resume intake and displays
the live admission state separately from runtime connectivity. These controls
do not start or stop worker processes, resize capacity, or enable plugin
execution. Public execution submission remains disabled and sandbox verification
remains a release gate.
