# Etapa 4 — WORLD BUSINESS OS: implementační balík

Status: základní API a organizační CRUD existují; nově doplněna přihlášená frontendová konzole pro správu všech 20 resource families. Specializované doménové enginy a externí acceptance zůstávají otevřené.
Target branch: `worldcore-development`.

## Co tento commit skutečně dodává

- React komponentu `BusinessOSPanel` vloženou do existujícího pracovního prostředí.
- Přihlášení a registraci přes existující `/auth/register`, `/auth/login`, `/auth/me` a `/auth/logout`.
- Přístupový bearer token je držen pouze v paměti komponenty; po obnovení stránky se uživatel přihlásí znovu. Token se neukládá do localStorage.
- Načtení organizací přes `GET /organizations` a vytvoření přes `POST /organizations`.
- Výběr organizace; server nadále odvozuje tenant z autentizované organizace a členství.
- Navigaci všech 20 resource families.
- Seznam, vyhledávání, vytvoření, editaci s optimistic version a soft archive přes existující Business OS API.
- Metadata editor s validním JSON objektem; serverová validace a zákaz citlivých klíčů zůstávají autoritativní.
- Responzivní rozložení a chybové/stavové zprávy.

## Stávající serverové kontrakty využité komponentou

- `GET /organizations`
- `POST /organizations`
- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`
- `POST /auth/logout`
- `GET /organizations/{organization_id}/business/resources`
- `GET/POST /organizations/{organization_id}/business/{resource_type}`
- `GET/PATCH /organizations/{organization_id}/business/{resource_type}/{resource_id}`
- `POST /organizations/{organization_id}/business/{resource_type}/{resource_id}/archive`

## Co zůstává metadata-only nebo vyžaduje samostatný engine

Tento UI CRUD nepředstírá specializovanou doménovou implementaci. Následující schopnosti zůstávají samostatnými implementačními úkoly:
- CRM relationship graph, deduplikace, souhlasy a retenční automatizace.
- Lead scoring a obchodní analytika jako serverové, verzované výpočty.
- Projektové závislosti, kapacity, časové výkazy a notifikace.
- Kalendářové konektory, synchronizace a řešení konfliktů.
- Typované katalogové varianty, ceníky a cenová pravidla.
- Quote/order výpočty, fulfilment a vratky.
- Účetní kniha, daňový engine, platební párování, dobropisy a exportní adaptéry.
- Výdaje s OCR a schvalovací politikou; rozpočtové výpočty.
- Dodavatelské due diligence a procurement matching.
- Skladové pohyby, rezervace, inventura a oceňování.
- Binární úložiště dokumentů, malware scanning a retenční engine.
- Poskytovatel elektronického podpisu a důkazní evidence.
- Workflow runtime s capability grants, approval gates, idempotencí, retry a kompenzacemi.
- Produkční PostgreSQL adapter, observability, zálohování a disaster recovery.
- Kompletní lokalizace, accessibility review a národní právní validace.

## Bezpečnostní poznámky

- UI neodesílá tenant ID v payloadu business records.
- Všechny business requesty používají bearer session.
- Oprávnění musí být a zůstávají vynucována backendem.
- Token je pouze v paměti; není uložen v browser storage.
- JSON metadata nejsou určena pro hesla, API klíče, platební karty ani jiné tajné údaje.
- Registrace je dostupná jen podle pravidel existujícího AuthService; případné e-mailové ověření a produkční onboarding jsou samostatné provozní požadavky.

## Externí akceptace — pending

- [ ] Registrace a login, neplatné a expirované session.
- [ ] Logout a opětovné přihlášení po obnovení stránky.
- [ ] Uživatel bez organizace vytvoří organizaci.
- [ ] Více organizací a přepínání tenant kontextu.
- [ ] Viewer může číst, ale nemůže vytvářet ani upravovat.
- [ ] Member/admin/owner mají správné role.
- [ ] CRUD pro všech 20 resource families.
- [ ] Vyhledávání, prázdné stavy, stránkování a chyby.
- [ ] Konflikt verze vrací srozumitelnou chybu.
- [ ] Soft archive nemění historické záznamy na hard delete.
- [ ] Tenant isolation a audit.
- [ ] Mobilní rozložení, klávesnice a čtečky obrazovky.
- [ ] Security, privacy a performance review.

Buildy, testy a GitHub Actions nebyly spuštěny záměrně.


## Finance core — invoice and journal implementation

A tenant-scoped finance module now provides invoice drafts, controlled issuance and immutable double-entry journal postings. The API reuses the existing organization membership service. See `docs/ETAPA_04_WORLD_BUSINESS_OS_FINANCE_ACCEPTANCE.md` for routes, boundaries and external acceptance scenarios.

This is a finance foundation, not a certified accounting or tax product: line tax amounts are supplied as reviewed values; issuance requires a tax review reference but does not independently validate the evidence or legal treatment. Payment processing, allocation, credit notes, statutory reporting, FX and PostgreSQL remain outside this implementation.


The invoices section in the Business OS console now uses the specialized finance API for draft creation, invoice listing and administrator-controlled issuance. It collects integer minor-unit values and a tax-review reference; it does not calculate tax or claim legal validation.


Finance invoice creation is gated by the existing global currency registry: only currency codes with independently approved active metadata can be used. The UI displays raw integer minor units and does not assume that every currency has two decimal places.


## CRM typed domain services

The CRM domain now stores tenant-scoped customer, contact and lead entities with case-insensitive email deduplication across those types within an organization. Lead qualification is a controlled lifecycle transition. Purpose-specific marketing and service-update consent records require evidence references for recorded decisions, and CRM events are append-only. See `docs/ETAPA_04_WORLD_BUSINESS_OS_CRM_ACCEPTANCE.md`.

This does not yet provide contact merge, external enrichment, campaign execution, lead scoring, automated customer conversion, cross-tenant identity resolution or jurisdiction-certified privacy retention.

The customer, contact and lead navigation entries now render a specialized CRM workspace with entity creation, search, detail, lead qualification and consent capture. The UI uses the tenant CRM API and does not claim to verify evidence or execute outbound marketing.
