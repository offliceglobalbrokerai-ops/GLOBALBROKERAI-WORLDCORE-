# WORLDCORE Intelligence Services

This milestone adds seven local-first service domains backed by the shared SQLite database.

## Domains
1. **DATA CORE** — structured records for companies, suppliers, investors, customers, products, tenders, patents, people and opportunities; each record retains source provenance.
2. **KNOWLEDGE GRAPH** — explicit typed relationships between existing records.
3. **DISCOVERY ENGINE** — bounded text search over record names, descriptions and attributes.
4. **MATCHING ENGINE** — deterministic tag-overlap recommendations with transparent matched terms and a normalized score. It is a baseline matcher, not an ML claim.
5. **AI AGENT NETWORK** — metadata-only agent registry. Agents are disabled by default; registration does not execute code.
6. **APPROVAL CENTER** — durable pending/approved/rejected decisions with one-way transitions and decision attribution.
7. **GLOBAL MONITORING** — append-only event history for local market and system signals.

## API
- `POST /intelligence/records`, `GET /intelligence/records`, `GET /intelligence/records/{id}`
- `POST /intelligence/graph/links`, `GET /intelligence/graph/links`
- `GET /intelligence/discover?q=...`, `GET /intelligence/match/{record_id}`
- `POST /intelligence/agents`, `GET /intelligence/agents`, `POST /intelligence/agents/{id}/enable|disable`
- `POST /intelligence/approvals`, `GET /intelligence/approvals`, `POST /intelligence/approvals/{id}/decision`
- `POST /intelligence/events`, `GET /intelligence/events`

All endpoints inherit WORLDCORE bearer-token middleware when tokens are configured. Local SQLite is the default. No external API, hosted service, paid model or plugin code execution is required. Deployments exposed beyond loopback must use the guarded launcher and a strong administrator token.

## Boundaries and next work
Discovery currently uses SQLite LIKE queries; matching uses explicit tags and is explainable, not semantic AI. Monitoring stores events supplied by trusted local callers; it does not crawl external sources. Agent entries are descriptors only and do not run. Approval records gate decisions but do not execute the approved action. Next work: source connectors with explicit user consent, migrations, tenant isolation, richer ranking, retention controls, RBAC and UI workflows.
