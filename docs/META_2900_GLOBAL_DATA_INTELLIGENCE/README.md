# META-2900 – Global Data Intelligence & Knowledge Core

**Status:** DOCUMENTED – návrhová specifikace. Implementace, testy, ověření a nasazení nejsou potvrzeny.

## Cíl
Globální datové a znalostní jádro pro jednotlivce, firmy, instituce, platformy a zákazníky napříč státy. Povinné jsou tenant isolation, jurisdikční pravidla, datová suverenita, účelové omezení a auditovatelnost.

## Deset modulů
1. META-2901 – Global Data Fabric
2. META-2902 – Universal Data Ingestion Gateway
3. META-2903 – Data Quality and Lineage Engine
4. META-2904 – Global Metadata and Schema Registry
5. META-2905 – Universal Knowledge Graph
6. META-2906 – Global Search and Discovery
7. META-2907 – Real-Time Analytics and Stream Intelligence
8. META-2908 – Data Interoperability and Exchange
9. META-2909 – Data Governance and Lifecycle
10. META-2910 – Intelligence Evidence and Explainability

## Zásady
- Každý požadavek je autorizován serverem podle identity, tenant scope, účelu a jurisdikce.
- Původ dat, transformace a verze schématu musí být dohledatelné.
- Neznámá klasifikace nebo jurisdikce neznamená automatické sdílení.
- Vyhledávání nesmí prozradit existenci nepřístupných záznamů.
- Importy a streamy mají validaci, karanténu, limity, backpressure a obnovu.
- Free Core má lokální výchozí režim; externí služby jsou volitelné.
- Analytický/AI výstup není automaticky ověřený fakt ani oprávnění k akci.

## Řídicí dokumenty
- DEPENDENCY_MAP.md – pořadí a systémové závislosti.
- API_DATA_CONTRACTS.md – návrhová API a datové kontrakty.
- SECURITY_REQUIREMENTS.md – hrozby, kontroly a akceptační testy.
- COST_REGISTER.md – lokální varianty a nákladová ochrana.
- IMPLEMENTATION_STATUS.md – stav každého modulu.

## Stav
Tato etapa přidává dokumentaci. Neimplementuje datovou platformu ani znalostní graf.
