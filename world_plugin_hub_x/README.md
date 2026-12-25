# WORLD PLUGIN HUB X

A global digital economy platform concept and executable pilot built on the existing GLOBALBROKERAI-WORLDCORE repository.

## Product direction

One account and one coherent platform for people and organizations to learn, work, sell, build, and operate digital services. The commercial focus is to connect real customer demand with providers who can deliver measurable work.

## What is implemented in this branch

- Product, market and modular architecture documentation.
- A small standalone FastAPI catalogue and SQLite opportunity register.
- An authenticated marketplace pilot mounted inside the existing WORLDCORE API.
- Provider service listings, customer demand posts, category matching and provider-interest records.
- Reuse of existing WORLDCORE bearer account sessions; no duplicate identity store.
- Automated tests for the standalone API and marketplace buyer/provider flow (not yet executed in CI).

The marketplace is an early lead-generation pilot, not a production marketplace. It does not process payments, verify providers, provide escrow, guarantee work or guarantee income. Organization-level tenant authorization, moderation, messaging, dispute handling and payment integration remain incomplete.

## Run locally

Install from the repository root:

```bash
python -m pip install -e ".[dev]"
```

The integrated API is the primary entry point:

```bash
uvicorn worldcore.app:app --host 127.0.0.1 --port 8000
```

Use the existing WORLDCORE account routes to register and log in, then send the returned bearer token to `/hub/*` routes. Open `http://127.0.0.1:8000/docs` for the API schema.

The separate local prototype remains available:

```bash
uvicorn world_plugin_hub_x.api.app:app --host 127.0.0.1 --port 8010
```

## Marketplace endpoints

See [MARKETPLACE_PILOT.md](MARKETPLACE_PILOT.md) for routes, request fields, privacy boundaries and release gates.

## Initial prototype endpoints

- `GET /health`
- `GET /v1/catalog/modules`
- `GET /v1/opportunities`
- `POST /v1/opportunities`

## Design principles

1. Build on the existing WORLDCORE kernel and account identity.
2. Keep services modular and use one identity and policy layer.
3. Make demand and earnings depend on real, verifiable work or sales.
4. No guaranteed-income claims, fake jobs, paid-to-work schemes or pyramid mechanics.
5. External providers are opt-in and their costs and data handling must be documented.
6. Treat payment, employment, financial, VPN and hosting features as jurisdiction-dependent regulated areas.
7. Do not execute third-party plugins without a separately validated OS-level sandbox.

See [PRODUCT_BLUEPRINT.md](PRODUCT_BLUEPRINT.md), [ARCHITECTURE.md](ARCHITECTURE.md), [ECONOMICS.md](ECONOMICS.md), [SECURITY.md](SECURITY.md), and [ROADMAP.md](ROADMAP.md).
