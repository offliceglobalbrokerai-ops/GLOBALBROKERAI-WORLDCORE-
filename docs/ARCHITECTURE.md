# Architecture

## Design goals
WORLDCORE is modular, local-first, auditable, and usable without paid cloud services.

## Initial service
The first API is a small FastAPI application. Its health endpoint has no database, network, model, or credential dependency.

## Intended boundaries
- **Kernel:** lifecycle, configuration, capability registry, events.
- **Orchestrator:** provider-neutral task routing.
- **Plugins:** declarative manifests, explicit lifecycle controls and deny-by-default permission grants. Current plugin registration stores metadata only; it does not execute plugin code.
- **Persistence:** repository interfaces with SQLite default and optional PostgreSQL.
- **IDE:** React + TypeScript client.
- **PICO:** analytics and intelligence services.
- **Installer:** reproducible local setup, including Termux.

## Cost and privacy rules
1. Local execution is the default.
2. Remote providers are disabled unless explicitly configured.
3. No silent fallback to a paid API.
4. Secrets are supplied through environment variables and never committed.
5. Plugins declare permissions before activation.
6. Network access is opt-in and documented.

## Plugin execution safety
The initial Plugin Engine validates and catalogs declarative manifests, supports register/enable/disable operations, and grants only permissions declared by a manifest after an explicit API request. It does not import, install, or execute third-party code. The capability policy is an application-level control, not an operating-system sandbox. Do not expose the unauthenticated management API to an untrusted network.

## Current limitation
The IDE, background task worker, durable plugin storage, plugin package installation, process isolation, authentication and production deployment remain unimplemented.
