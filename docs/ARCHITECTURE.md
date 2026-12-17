# Architecture

## Design goals
WORLDCORE is modular, local-first, auditable, and usable without paid cloud services.

## Initial service
The first API is a small FastAPI application. Its health endpoint has no database, network, model, or credential dependency.

## Intended boundaries
- **Kernel:** lifecycle, configuration, capability registry, events.
- **Orchestrator:** provider-neutral task routing.
- **Plugins:** explicitly permissioned extensions.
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

## Current limitation
Only the minimal API foundation is implemented in this milestone. The other components remain planned.
