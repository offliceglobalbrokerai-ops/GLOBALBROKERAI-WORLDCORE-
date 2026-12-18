# WORLD BUSINESS OS — External Acceptance Matrix

Stav: připraveno k externímu ověření; žádná položka není označena jako passed bez důkazu z testovacího prostředí.

## A. Základní backendová infrastruktura

| Kontrola | Stav |
|---|---|
| 20 tenant-scoped resource families | Implementační základ existuje |
| Organization membership authorization | Implementační základ existuje |
| Role viewer/member/admin/owner | Implementační základ existuje |
| Optimistic version checks | Implementační základ existuje |
| Append-only business audit events | Implementační základ existuje |
| Soft archive | Implementační základ existuje |
| Bounded metadata a secret-field rejection | Implementační základ existuje |

## B. Frontendová integrační konzole

| Kontrola | Stav |
|---|---|
| Registrace a login přes existující účet | Implementováno, neotestováno |
| Bearer token pouze v paměti komponenty | Implementováno, neotestováno |
| Načtení a vytvoření organizace | Implementováno, neotestováno |
| Přepínání organizace | Implementováno, neotestováno |
| Navigace 20 oblastí | Implementováno, neotestováno |
| List/search/create/update/archive | Implementováno, neotestováno |
| Konflikt optimistic version | Napojeno na backend, neotestováno |
| Responzivní UI | Implementováno, neotestováno |

## C. Doménové enginy — stále otevřené

| Doména | Stav |
|---|---|
| CRM graph, deduplication, consent/retention | Pending |
| Lead scoring a sales analytics | Pending |
| Project planning, dependencies, capacity | Pending |
| Calendar sync a conflict resolution | Pending |
| Typed product/pricing contracts | Pending |
| Quote/order calculations a fulfilment | Pending |
| Ledger, tax, payment reconciliation | Pending |
| Expense OCR a approval policies | Pending |
| Budget calculation engine | Pending |
| Vendor due diligence a procurement matching | Pending |
| Stock movements, reservations, valuation | Pending |
| Document binary storage a malware scanning | Pending |
| E-signature provider integration | Pending |
| Workflow runtime a capability execution | Pending |
| PostgreSQL production adapter a observability | Pending |
| Country-specific legal verification | Pending |

## D. Povinné externí testy

- [ ] Auth/session lifecycle a rate limits.
- [ ] Tenant isolation pro všechny 20 resource types.
- [ ] Role matrix a read-only viewer.
- [ ] API payload validation a secret rejection.
- [ ] Optimistic concurrency a archive semantics.
- [ ] Database migration, backup/restore a PostgreSQL compatibility.
- [ ] UI/API contract, responsive design a accessibility.
- [ ] Security review, penetration testing a privacy review.
- [ ] Doménové výpočty a jurisdikční pravidla po jejich implementaci.

Žádné buildy, testy ani GitHub Actions nebyly spuštěny v rámci tohoto commitu.
