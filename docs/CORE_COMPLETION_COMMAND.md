# WORLD CORE X — Core Completion Command

**Cíl:** dokončit první stabilní, lokálně spustitelnou a bezpečně integrovanou verzi jádra. Nejde o dokončení celého globálního ekosystému.

## Jediný integrační základ
- Integrační větev: `integration/worldcore-unification-20261222`.
- Agentní úkoly: existující Issues #13–#22; jejich mapování na větve je pevně definováno v `worldcore/ai/agent_fleet.py`.
- Lokální spouštěč: `worldcore-agent-fleet`; používá samostatné worktrees a Codex CLI.
- Nepoužívat ani nespouštět GitHub Actions.
- Nikdy nepracovat přímo do `main`.

## Provozní pravidla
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
- Issue: #13
- Větev: `agents/agent-01-coordination-20261222`
- Úkol: Proveď audit všech otevřených PR a deseti agentních větví. Urči jedinou integrační posloupnost pro integration/worldcore-unification-20261222. Zkontroluj duplicity, konflikty, závislosti a rozpory dokumentace. Nepřepisuj zdrojové moduly ostatních agentů. Vytvoř integrační matici: modul, vlastník, větev, závislosti, testy, stav, blokery. Navrhni pořadí slučování a seznam release blockerů.

### Agent 02 — Kernel & Security
- Issue: #14
- Větev: `agents/agent-02-kernel-security-20261222`
- Úkol: Dokonči kernel pro první stabilní WORLD CORE X: lifecycle, capability checks, authz na všech relevantních operacích, bezpečné chyby, audit, konfigurace a recovery. Prověř tenant context a legacy neomezené routy. Plugin/agent kód nikdy nespouštěj uvnitř API procesu; bez OS sandboxu fail closed. Přidej regresní a negativní testy. Zachovej Free Core.

### Agent 03 — Free Core & Database
- Issue: #15
- Větev: `agents/agent-03-free-core-database-20261222`
- Úkol: Prověř SQLite store, schéma a migrace, transakce, obnovu po přerušení, integritu a tenant scoping. Oprav známé chyby persistence a migrations. Zajisti permanentní local-first Free Core bez billing, cloudu, remote license validation nebo povinných placených API. Přidej testy migrací, obnovy, izolace a exportu. Žádné destruktivní migrace.

### Agent 04 — AI Orchestrator
- Issue: #16
- Větev: `agents/agent-04-ai-orchestrator-20261222`
- Úkol: Dokonči bezpečný orchestrator: explicitní provider routing, task lifecycle, atomic claims, crash recovery/leases, cancellation, bounded retries, timeouts a audit. Bez silent paid-provider fallback. Přidej lokální testy s fake providerem; live Ollama testy označ odděleně. Zajisti, že úlohy respektují tenant, capability a consent.

### Agent 05 — AI Personal X
- Issue: #17
- Větev: `agents/agent-05-ai-personal-20261222`
- Úkol: Zajisti bezpečné napojení Personal X na account/session, consent, orchestrator a audit. Consent není aktivní OAuth spojení. Nedokončené OAuth/token storage/provider adaptéry jasně označ jako nepodporované. Přidej integrační testy a zachovej opt-in.

### Agent 06 — Plugin Hub
- Issue: #18
- Větev: `agents/agent-06-plugin-hub-20261222`
- Úkol: Dokonči plugin lifecycle, manifest/schema validation, integrity, dependency checks, grants a audit. Instalace balíčku nesmí spouštět jeho kód. Runtime execution musí být vypnutý/fail-closed, dokud není nezávisle ověřen OS sandbox s limity a izolací. Přidej adversarial archive/manifest testy.

### Agent 07 — PICO
- Issue: #19
- Větev: `agents/agent-07-pico-analytics-20261222`
- Úkol: Prověř tenant isolation pro všechny PICO routy, historii, mazání a export. Zachovej deterministickou deskriptivní analytiku. Oprav chyby API/auth a přidej cross-tenant negativní testy a regresní testy.

### Agent 08 — Jurisdiction Registry
- Issue: #20
- Větev: `agents/agent-08-jurisdictions-20261222`
- Úkol: Zajisti verzovaná právní metadata se zdroji, platností, stavem ověření a testy. Neoznačuj neověřené profily jako právně potvrzené. Jádro nesmí dělat právní rozhodnutí.

### Agent 09 — Business OS
- Issue: #21
- Větev: `agents/agent-09-business-os-20261222`
- Úkol: Zmapuj existující služby a jejich závislosti na účtech, organizacích, rolích, tenant scope, auditu a API. Nezapínej skutečné platby. Přidej minimální integrační testy.

### Agent 10 — Global Readiness
- Issue: #22
- Větev: `agents/agent-10-global-readiness-20261222`
- Úkol: Vytvoř lokální release test plan bez GitHub Actions. Ověř pytest, Ruff, frontend build, migrations, tenant isolation, secrets/dependencies, backup/restore a Termux smoke test. Testy označ PASS jen po spuštění.

## Integrace
- Agentní běh používá výhradně Issues #13–#22 a výchozí základ `integration/worldcore-unification-20261222`.
- Koordinátor kontroluje konflikty, API kontrakty, migrace a pořadí integrace.
- Test Engineer eviduje přesné příkazy, prostředí a výstupy.
- Release blocker zůstává otevřený, dokud není opraven a testem ověřen.
- PR #11 má základ `security/p0-hardening-20261221`, nikoliv tuto integrační větev; před jakýmkoliv převzetím je nutná kontrola ancestry a diffu. Neprovádět automatické slučování.
- PR #12 je volitelný konektorový návod a není blocker jádra.

## Report každého agenta
1. Commit SHA a změněné soubory.
2. Co bylo implementováno.
3. Příkazy testů a přesný výsledek.
4. Neprovedené testy a důvod.
5. Rizika, závislosti a otevřené blokery.
6. Návrh PR do integrační větve; žádný agent nesmí sám mergeovat.
