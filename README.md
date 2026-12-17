# GLOBALBROKERAI-WORLDCORE

A modular, local-first intelligence platform designed to run without mandatory paid services.

## Principles

- Local-first execution; no mandatory hosted AI API.
- No automatic fallback to paid providers.
- Ollama integration is optional and explicitly configured.
- SQLite is the default for local development; PostgreSQL is optional.
- Docker and hosted deployment are optional.
- External integrations must be opt-in and document their cost and data handling.

## Project status

This repository is being initialized. Components are implemented incrementally and are not considered complete until automated tests pass.

## Planned components

1. WORLDCORE Kernel
2. AI Orchestrator
3. Plugin Engine
4. FastAPI service and persistence layer
5. WORLDCORE IDE (React + TypeScript)
6. PICO Intelligence and analytics
7. Termux installer

## Development

The initial milestone establishes a minimal API, tests, documentation, and continuous integration. See [docs/ROADMAP.md](docs/ROADMAP.md) as implementation progresses.

## License

MIT. See [LICENSE](LICENSE).
