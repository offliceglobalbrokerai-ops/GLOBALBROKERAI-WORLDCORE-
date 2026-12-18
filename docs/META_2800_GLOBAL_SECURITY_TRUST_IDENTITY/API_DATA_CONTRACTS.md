# META-2800 – API and Data Contracts

## Společný envelope
```json
{
  "schema_version": "1.0",
  "resource_id": "opaque-id",
  "principal_id": "server-resolved",
  "tenant_id": "server-resolved",
  "policy_version": "immutable-version",
  "correlation_id": "opaque-id",
  "created_at": "2026-12-18T00:00:00Z"
}
```
Příklad je pouze návrhový kontrakt, nikoli skutečný záznam.

## Návrhové endpointy
- `GET /security/meta-2800/{resource_id}` – čtení v rámci oprávnění.
- `POST /security/meta-2800/{resource_id}/evaluate` – idempotentní vyhodnocení policy.
- `POST /security/meta-2800/{resource_id}/revoke` – revokace s oprávněním a auditním důvodem.
- `GET /security/meta-2800/{resource_id}/history` – stránkovaná auditní historie.

Endpointy jsou návrhové; nejsou tvrzením, že existují v aplikaci.

## Kontraktní pravidla
- JSON UTF-8, UTC ISO-8601, explicitní schema version.
- Mutace vyžadují idempotency key, actor ID odvozené serverem a correlation ID.
- Tenant a role odvozuje a ověřuje server; nikdy jim slepě nedůvěřuje z request body.
- Chyby obsahují stabilní code a bezpečné message, nikoli stack trace, tokeny nebo tajemství.
- Nepodporovaná kritická verze, chybějící issuer nebo neověřený podpis vedou k odmítnutí.
- Změny schématu jsou aditivní v minor verzi; breaking změny vyžadují major verzi a migraci.

## Auditní události
- `security.identity.created`
- `security.authentication.succeeded`
- `security.authentication.denied`
- `security.authorization.denied`
- `security.credential.revoked`
- `security.policy.changed`
Každá událost nese minimální metadata, původ, verzi policy a korelační ID; nikdy vlastní tajemství.
