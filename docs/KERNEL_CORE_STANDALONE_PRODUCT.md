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
| Workers | Read-only persisted execution inventory with status filters and a safe selected-record detail view; shows priority, heartbeat, lease expiry, lease validity (valid/expired/unknown), and error code while excluding sensitive tenant/request/lease data |
| Security | Explicit security readiness and locked high-risk controls |
| Diagnostics | Python/platform information and component file checks |
| Audit & Events | Honest availability status; does not invent events when no verified event source is connected |
| Configuration | Read-only view of current product boundaries |

The toolbar supports manual refresh, configurable automatic refresh (off / 5 / 15 / 30 seconds), copying the current status report, and exporting the status plus database snapshot to a user-selected JSON file. The refresh timer is cancelled when the window closes. The runtime, audit, and configuration panels read the existing SQLite store using SQLite read-only mode. The database is never initialized or migrated by this inspector. Set `WORLDCORE_KERNEL_DB` to select a database file; the default is `data/worldcore.db` relative to the process working directory.

## Identity and role authorization

The new `worldcore.kernel_product.authorization` policy evaluates an authenticated `Principal` using an explicit role-to-permission matrix:

| Role | Intended authority |
|---|---|
| `viewer` | Read status, components, worker metadata, and audit records |
| `operator` | Viewer permissions plus worker lifecycle permission (no lifecycle API is exposed yet) |
| `security_admin` | Read permissions plus policy, credential, and sandbox administration permissions |
| `owner` | Explicit full product permissions, including user and role administration |

Unknown roles, unknown permissions, malformed identities, and tenant-scope mismatches fail closed. Tenant-scoped checks require an explicit matching tenant ID; there is no implicit cross-tenant access. The policy module does not authenticate users, create sessions, or grant operating-system permissions.

The current HTTP API still has one locally configured bearer credential, resolved to one actor and role from process environment settings:

- `WORLDCORE_KERNEL_API_TOKEN`: required secret, at least 32 UTF-8 bytes.
- `WORLDCORE_KERNEL_API_ACTOR_ID`: optional actor identifier; defaults to `local-api`.
- `WORLDCORE_KERNEL_API_ROLE`: optional role; defaults to `viewer`.
- `WORLDCORE_KERNEL_API_TENANT_ID`: optional tenant scope.

The API validates actor and role configuration and applies `kernel.status.read` before returning inventory. The role policy is a reusable authorization boundary, not a complete user directory or session-management system. Do not assign privileged roles to this single-token endpoint as a substitute for individual user authentication and audited administration.

## Credential primitives

The standalone package includes `worldcore.kernel_product.credentials`:

- Passwords are hashed with scrypt using a fresh random salt and fixed, bounded work parameters.
- Password verification rejects malformed or unsupported hash parameters rather than accepting caller-selected expensive settings.
- API tokens can be generated with the operating system's cryptographic random source and stored as SHA-256 digests; this is appropriate only for high-entropy generated tokens, not human passwords.
- Digest verification uses constant-time comparison.

These are primitives for a future account store. They do not yet create users, persist password hashes, manage sessions, implement recovery or MFA, or replace the current environment-configured bearer token in the HTTP server. Do not treat their presence as a complete account system.

## Safety boundary

This desktop application is an inspection and reporting interface, not yet a privileged kernel administrator. The following capabilities remain unavailable:

- Starting or stopping kernel execution and workers; the Workers panel is strictly observational.
- Installing, enabling, disabling, or mutating modules.
- Changing security policy, permissions, credentials, or runtime configuration.
- Remote administration or network exposure.
- Claiming that sandbox isolation, audit integrity, or production health has been independently verified.

Disabled controls are intentional. They must not be enabled by UI changes alone. Before adding mutating controls, implement individual authenticated identities and sessions, durable role assignment, tenant-aware authorization at every resource boundary, tamper-evident audit, transaction boundaries, concurrency/race protection, recovery behavior, and independently reviewed OS-level sandbox enforcement. UI state must never be treated as the security authority.

## Local API and CLI

    python -m worldcore.kernel_product.cli status
    export WORLDCORE_KERNEL_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export WORLDCORE_KERNEL_API_ROLE=viewer
    python -m worldcore.kernel_product.server --host 127.0.0.1 --port 8765

The HTTP interface requires FastAPI and Uvicorn. The status endpoint requires the bearer token configured through `WORLDCORE_KERNEL_API_TOKEN`; tokens shorter than 32 UTF-8 bytes are rejected. Send it in the `Authorization: Bearer <token>` header. The token is read from the process environment and is never accepted in a URL or query parameter. Missing or invalid authentication fails closed.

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
2. Add individual local user/session management, secure credential storage, password or device-bound authentication, recovery, and audited role assignment.
3. Enforce tenant authorization at each worker, event, audit, and resource access boundary.
4. Integrate the kernel's real health, event, and audit interfaces through narrow adapters; the current Workers panel reads persisted execution records but does not control worker lifecycle. Legacy execution tables without newer priority/heartbeat columns are displayed with explicit empty/default values.
5. Implement transactional configuration and lifecycle operations with durable audit and recovery.
6. Prove sandbox isolation independently before enabling execution.
7. Build, test, sign, and document platform-specific installers and upgrade/rollback.
8. Complete accessibility, localization, threat modeling, and independent security review.

## CI

Validation is intended to run locally. No GitHub Actions workflow is added.
