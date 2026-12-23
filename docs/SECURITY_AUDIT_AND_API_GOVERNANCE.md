# Security Audit Journal X and Public API Governance X

## Security Audit Journal X

The SecurityAuditJournal provides a SQLite-backed append-only event journal:
- bounded metadata envelope and SHA-256 link to the previous event;
- BEGIN IMMEDIATE serializes concurrent writers on the same SQLite database;
- database triggers reject UPDATE and DELETE;
- verify() checks sequence linkage and every event hash;
- in-memory SQLite uses a retained shared-cache anchor.

The API request boundary records method, normalized route prefix, status, request ID and authenticated account actor when available. It excludes query strings, request bodies, credentials and arbitrary headers.

This is tamper-evident, not independently immutable against a database owner who can replace the database or drop triggers. Production deployments should export signed checkpoints and protected backups. HTTP audit integration is best-effort: journal failure does not turn a completed API request into a 500. Retention and external checkpoint signing are not implemented.

## Public API Governance X

RequestGovernanceMiddleware:
- accepts a valid UUID request ID or creates one;
- returns it in X-Request-ID and ASGI request state;
- enforces WORLDCORE_API_MAX_BODY_BYTES (default 16 MiB), including chunked streams without Content-Length;
- rejects oversized requests with HTTP 413 and stable error.code / request_id fields;
- audits bounded metadata only.

Existing FastAPI route-specific error contracts remain unchanged; Pydantic route schemas remain responsible for field validation. Reverse-proxy client identity and trusted forwarded headers are not used.

## Verification

Focused tests are in tests/test_security_audit.py. They cover append/verify, immutability triggers, tamper detection, memory mode, validation, request IDs, metadata audit and streamed-body limits. Tests were added but not executed during the GitHub-only implementation session.
