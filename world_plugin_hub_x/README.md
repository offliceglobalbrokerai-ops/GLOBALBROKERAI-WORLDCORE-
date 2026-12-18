# WORLD PLUGIN HUB X

A global digital economy platform concept and executable foundation built on the existing GLOBALBROKERAI-WORLDCORE repository.

## Product promise

One account and one coherent platform for people and organizations to learn, work, sell, build, operate digital services, and earn from real customer value.

## What this delivery contains

- Product and market architecture
- Modular service catalogue
- Demand-to-income operating model
- Monetization and unit-economics framework
- Security, trust, privacy and regulatory boundaries
- A small runnable FastAPI foundation exposing the public module catalogue and a SQLite-backed opportunity register
- Automated tests for the initial API foundation

This is a foundation release, not a claim that every listed cloud, VPN, payment, marketplace, employment or education service is already implemented. Those require separate integrations, operational controls, contracts, licences and testing.

## Run locally

From the repository root:

```bash
python -m pip install -e ".[dev]"
uvicorn world_plugin_hub_x.api.app:app --host 127.0.0.1 --port 8010
```

Open `http://127.0.0.1:8010/docs`.

The service uses a local SQLite database. Set `WORLD_PLUGIN_HUB_DB` to choose another database path. Do not expose this prototype publicly or use it to process real payments or sensitive customer data.

## Initial endpoints

- `GET /health`
- `GET /v1/catalog/modules`
- `GET /v1/opportunities`
- `POST /v1/opportunities`

The opportunity register is a basic foundation. Authentication, moderation, tenant isolation, payment settlement, fraud controls and production-grade migrations are future milestones.

## Design principles

1. Build on the existing WORLDCORE kernel; do not replace working code blindly.
2. Keep services modular and use one identity and policy layer.
3. Make demand and earnings depend on real, verifiable work or sales.
4. No guaranteed-income claims, fake jobs, paid-to-work schemes or pyramid mechanics.
5. External providers are opt-in and their costs and data handling must be documented.
6. Treat payment, employment, financial, VPN and hosting features as jurisdiction-dependent regulated areas.
7. Do not execute third-party plugins without a separately validated OS-level sandbox.

See [PRODUCT_BLUEPRINT.md](PRODUCT_BLUEPRINT.md), [ARCHITECTURE.md](ARCHITECTURE.md), [ECONOMICS.md](ECONOMICS.md), [SECURITY.md](SECURITY.md), and [ROADMAP.md](ROADMAP.md).
