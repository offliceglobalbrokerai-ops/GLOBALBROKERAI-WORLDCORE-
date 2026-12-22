# WORLD CORE X — Core Completion Command

**Cíl:** dokončit první stabilní, lokálně spustitelnou a bezpečně integrovanou verzi jádra. Nejde o dokončení celého globálního ekosystému.

## Provozní pravidla
- Integrační cíl: `worldcore-development`. Nikdy nepracovat přímo do `main`.
- Nepoužívat ani nespouštět GitHub Actions.
- Free Core zůstává permanentní, local-first, bez povinného cloudu, plateb, remote licence a placeného AI API.
- Každá změna musí mít testy, dokumentaci, jasného vlastníka a kontrolu diffu.
- Žádné slučování pouze podle existence kódu. Vyžadovat skutečně provedené lokální testy a záznam prostředí/výsledků.
- Žádný plugin/agent kód uvnitř API procesu; execution fail-closed bez ověřeného OS sandboxu.
- Tenant/principal/role se odvozují ze serverové autentizované identity, ne z request body.
- Nedělat destruktivní migrace, force push ani přepis cizí práce.
- Agentní větve jsou pracovní prostory, nikoli důkaz, že agent autonomně běží.

## Definice dokončení
1. Čistá instalace a lokální spuštění.
2. Databáze, migrace, recovery a export.
3. Identity, sessions, role a tenant isolation na všech vystavených operacích.
4. Kernel lifecycle, capability enforcement, audit a bezpečné chování při chybě.
5. AI Orchestrator s explicitním providerem, atomickými úlohami, recovery a cancellation.
6. Plugin registry/install bez spuštění cizího kódu; execution blokován do ověření sandboxu.
7. PICO a základní služby bezpečně tenant-scoped.
8. WORLDCORE IDE kompatibilní se stabilním API.
9. Lokální test suite, frontend build, migration, security a backup/restore evidence.
10. Instalační a provozní dokumentace pro Termux/Ubuntu.

## Pracovní role
### Agent 01 — Chief Coordinator
- Větev: `agents/agent-01-coordination-20261222`
- Rozsah: Řízení integrace a architektury
- Úkol: Proveď audit všech otevřených PR a deseti agentních větví. Urči jedinou integrační posloupnost pro worldcore-development. Zkontroluj duplicity, konflikty, závislosti a rozpory dokumentace. Nepřepisuj zdrojové moduly ostatních agentů. Vytvoř integrační matici: modul, vlastník, větev, závislosti, testy, stav, blokery. Navrhni pořadí slučování a seznam release blockerů.

### Agent 02 — Kernel & Security
- Větev: `agents/agent-02-kernel-security-20261222`
- Rozsah: Kernel, autorizace a bezpečnostní hranice
- Úkol: Dokonči kernel pro první stabilní WORLD CORE X: lifecycle, capability checks, authz na všech relevantních operacích, bezpečné chyby, audit, konfigurace a recovery. Prověř tenant context a legacy neomezené routy. Plugin/agent kód nikdy nespouštěj uvnitř API procesu; bez OS sandboxu fail closed. Přidej regresní a negativní testy. Zachovej Free Core.

### Agent 03 — Free Core & Database
- Větev: `agents/agent-03-free-core-database-20261222`
- Rozsah: Databáze, migrace a trvalé Free Core
- Úkol: Prověř SQLite store, schéma a migrace, transakce, obnovu po přerušení, integritu a tenant scoping. Oprav známé chyby persistence a migrations. Zajisti permanentní local-first Free Core bez billing, cloudu, remote license validation nebo povinných placených API. Přidej testy migrací, obnovy, izolace a exportu. Žádné destruktivní migrace.

### Agent 04 — AI Orchestrator
- Větev: `agents/agent-04-ai-orchestrator-20261222`
- Rozsah: Řízení AI úloh a providerů
- Úkol: Dokonči bezpečný orchestrator: explicitní provider routing, task lifecycle, atomic claims, crash recovery/leases, cancellation, bounded retries, timeouts a audit. Bez silent paid-provider fallback. Přidej lokální testy s fake providerem; live Ollama testy označ odděleně. Zajisti, že úlohy respektují tenant, capability a consent.

### Agent 05 — AI Personal X
- Větev: `agents/agent-05-ai-personal-20261222`
- Rozsah: Osobní asistent – pouze základní integrace s jádrem
- Úkol: V této fázi nebuduj nové komerční funkce. Prověř, že Personal X bezpečně používá account/session, consent, orchestrator a audit jádra. Consent nesmí být zaměněn za aktivní OAuth spojení. Nedokončené OAuth/token storage/provider adaptéry jasně označ jako nepodporované. Přidej integrační testy a zachovej opt-in.

### Agent 06 — Plugin Hub
- Větev: `agents/agent-06-plugin-hub-20261222`
- Rozsah: Manifesty, oprávnění a bezpečná správa pluginů
- Úkol: Dokonči plugin lifecycle, manifest/schema validation, integrity, dependency checks, grants a audit. Instalace balíčku nesmí spouštět jeho kód. Runtime execution musí být vypnutý/fail-closed, dokud není nezávisle ověřen OS sandbox s limity a izolací. Přidej adversarial archive/manifest testy, upgrade/rollback návrh a dokumentaci.

### Agent 07 — PICO
- Větev: `agents/agent-07-pico-analytics-20261222`
- Rozsah: PICO jako bezpečná core služba
- Úkol: Prověř tenant isolation pro všechny PICO routy a související historii, mazání a export. Zachovej deterministickou deskriptivní analytiku bez predikcí nebo rozhodování. Oprav chyby API/auth a přidej cross-tenant negativní testy, persistence testy a regresní testy. Nepřidávej zatím pokročilé analytické funkce.

### Agent 08 — Jurisdiction Registry
- Větev: `agents/agent-08-jurisdictions-20261222`
- Rozsah: Verzionovaný registr jurisdikcí
- Úkol: Zajisti, aby jurisdikční registry byly verzované, měly zdroje, platnost, stav ověření a testy. Neoznačuj neověřené profily jako právně potvrzené. Ověř datovou integritu a bezpečné chování při chybějících/neověřených pravidlech. Jádro nesmí dělat právní rozhodnutí. Připrav jen bezpečné rozhraní pro další fázi.

### Agent 09 — Business OS
- Větev: `agents/agent-09-business-os-20261222`
- Rozsah: Kompatibilita Business OS s jádrem
- Úkol: V této fázi nerozšiřuj 20 oblastí Business OS. Zmapuj existující služby a jejich závislosti na účtech, organizacích, rolích, tenant scope, auditu a API. Odstraň/označ nebezpečné neautorizované vstupy a vytvoř minimální integrační testy. Žádné platby ani produkční fakturace.

### Agent 10 — Global Readiness
- Větev: `agents/agent-10-global-readiness-20261222`
- Rozsah: Release readiness, testování a provozní připravenost
- Úkol: Vytvoř lokální release test plan bez GitHub Actions. Ověř příkazy pro pytest, Ruff, frontend build, migrations, tenant isolation, secrets/dependencies, backup/restore a Termux smoke test. Testy skutečně spusť jen v dostupném prostředí; nikdy nevydávej napsané testy za spuštěné. Sepiš důkazy, blokery a release checklist. Žádné tvrzení o 8 miliardách uživatelů bez load testů.

## Integrace
- Každý agent pracuje pouze ve své větvi a předkládá změny jako PR do `worldcore-development`.
- Koordinátor kontroluje konflikty, API kontrakty, migrace a pořadí integrace.
- Test Engineer provádí nezávislou kontrolu a eviduje přesné příkazy, prostředí a výstupy.
- Release blocker zůstává otevřený, dokud není opraven a testem ověřen.
- První integrační priorita: otevřený PR #11 a jeho závislosti; PR #12 je volitelný konektorový návod a není blocker jádra.
- Starší PR se neslučují automaticky; nejprve porovnat jejich diffy s #11 a aktuální integrační větví.

## Report každého agenta
1. Commit SHA a změněné soubory.
2. Co bylo implementováno.
3. Příkazy testů a přesný výsledek.
4. Neprovedené testy a důvod.
5. Rizika, závislosti a otevřené blokery.
6. PR URL do `worldcore-development`.
