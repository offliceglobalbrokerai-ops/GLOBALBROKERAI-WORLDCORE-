# META-2700 – API and Data Contracts

## Obecná pravidla API
- Prefix návrhových endpointů: `/ops/meta-2700`.
- JSON UTF-8; časy UTC ISO-8601; explicitní verze schématu.
- Každá mutace vyžaduje idempotency key, correlation ID a auditní actor ID.
- Stránkování používá neprůhledný cursor; maximální velikost stránky je konfigurovaná serverem.
- Chyby mají stabilní `code`, bezpečný `message` a `correlation_id`; bez stack trace a tajných údajů.
- Klientem zaslané `tenant_id` a `region_id` jsou pouze požadavky; server je ověří proti identitě a politice.

## Společný datový obal
```json
{
  "schema_version": "1.0",
  "resource_id": "opaque-id",
  "tenant_id": "server-resolved",
  "region_id": "server-validated",
  "status": "proposed",
  "policy_version": "immutable-version",
  "source_refs": [],
  "correlation_id": "opaque-id",
  "created_at": "2026-12-18T00:00:00Z",
  "actor_id": "server-resolved"
}
```

Ukázka je pouze kontrakt, nikoli živý endpoint ani existující databázový záznam.

## Události
- `ops.meta2700.evaluated`
- `ops.meta2700.approval_recorded`
- `ops.meta2700.action_rejected`
- `ops.meta2700.evidence_attached`

Události jsou append-only, deduplikované stabilním event ID a propojené s auditní stopou.

## Kompatibilita
- Změny jsou aditivní v rámci minor verze.
- Odstranění nebo změna významu pole vyžaduje major verzi a migrační plán.
- Neznámá kritická pole nebo nepodporovaná verze vedou k odmítnutí požadavku.
- Export musí obsahovat verzi schématu a provenienci.
