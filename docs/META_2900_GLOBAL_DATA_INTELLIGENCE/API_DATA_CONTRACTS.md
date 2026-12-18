# META-2900 – API and Data Contracts

## Návrhový datový envelope
```json
{
  "schema_version": "1.0",
  "record_id": "opaque-id",
  "tenant_id": "server-resolved",
  "data_owner": "server-resolved",
  "classification": "unclassified|internal|confidential|restricted",
  "jurisdiction": "server-resolved",
  "purpose": "declared-purpose",
  "source_ref": "provenance-id",
  "created_at": "2026-12-18T00:00:00Z"
}
```
Jde o návrhový příklad, nikoli o potvrzené produkční schéma.

## Návrhové endpointy
- `POST /data/ingestion/jobs` – založení validovaného importu.
- `GET /data/catalog/schemas` – schémata dostupná volajícímu.
- `POST /data/quality/evaluate` – vyhodnocení kvality.
- `GET /data/lineage/{record_id}` – autorizovaná provenience.
- `POST /knowledge/entities/query` – oprávněné dotazy do znalostního grafu.
- `POST /intelligence/analytics/jobs` – analytická úloha s limity.
Endpointy jsou návrhové, nejsou tvrzením o existujících implementacích.

## Kontraktní pravidla
- UTC ISO-8601, UTF-8, explicitní schema version.
- Každý import obsahuje zdroj, vlastníka, účel, klasifikaci a jurisdikci.
- Idempotency key pro opakované importy a mutace.
- Stránkování, limity payloadu, timeouty a kvóty.
- Chyby neprozrazují nepřístupná data ani existenci cizích tenant záznamů.
- Breaking změny vyžadují major verzi a migrační plán.
