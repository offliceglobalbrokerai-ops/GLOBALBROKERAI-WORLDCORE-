# GLOBALBROKERAI Kernel Core — Standalone Product

## Product scope

This package provides a standalone local product shell around the existing `worldcore/kernel` implementation:

- Multi-panel Tkinter desktop control center.
- Authenticated local HTTP status API.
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

The toolbar supports manual refresh, configurable automatic refresh (off / 5 / 15 / 30 seconds), copying the current status report, and exporting the status plus database snapshot to a user-selected JSON file. The refresh timer is cancelled when the desktop window closes. The runtime, audit, and configuration panels read the existing SQLite store using SQLite read-only mode. The database is never initialized or migrated by this inspector. Set `WORLDCORE_KERNEL_DB` to select a database file; the default is `data/worldcore.db` relative to the process working directory.

## Safety boundary

This desktop application is an inspection and reporting interface, not yet a privileged kernel administrator. The following capabilities remain unavailable:

- Starting or stopping kernel execution and workers; the Workers panel is strictly observational.
- Installing, enabling, disabling, or mutating modules.
- Changing security policy, permissions, credentials, or runtime configuration.
- Remote administration or network exposure.
- Claiming that sandbox isolation, audit integrity, or production health has been independently verified.

Disabled controls are intentional. They must not be enabled by UI changes alone. Before adding mutating controls, implement and test authenticated actor identity, role/capability authorization, durable tamper-evident audit, transaction boundaries, concurrency/race protection, recovery behavior, and independently reviewed OS-level sandbox enforcement. UI state must never be treated as the security authority.

## Local API and CLI

    python -m worldcore.kernel_product.cli status
    export WORLDCORE_KERNEL_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    python -m worldcore.kernel_product.server --host 127.0.0.1 --port 8765

The HTTP interface requires FastAPI and Uvicorn. The status endpoint requires the bearer token configured through `WORLDCORE_KERNEL_API_TOKEN`; tokens shorter than 32 UTF-8 bytes are rejected. Send it in the `Authorization: Bearer <token>` header. The token is read from the process environment and is never accepted in a URL or query parameter. If no sufficiently strong token is configured, the status endpoint returns HTTP 503 rather than exposing kernel inventory without authentication.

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
2. Add authenticated local user/session management and role-based authorization; the local status API now has a static bearer-token gate but not user identities or roles.
3. Integrate the kernel's real health, event, and audit interfaces through narrow adapters; the current Workers panel reads persisted execution records but does not control worker lifecycle. Legacy execution tables without newer priority/heartbeat columns are displayed with explicit empty/default values.
4. Implement transactional configuration and lifecycle operations with durable audit and recovery.
5. Prove sandbox isolation independently before enabling execution.
6. Build, test, sign, and document platform-specific installers and upgrade/rollback.
7. Complete accessibility, localization, threat modeling, and independent security review.

## CI

Validation is intended to run locally. No GitHub Actions workflow is added.
