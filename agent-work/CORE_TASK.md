# Agent 03 — Free Core & Database

**Cíl:** Databáze, migrace a trvalé Free Core.

## Pracovní větev
`agents/agent-03-free-core-database-20261222`

## Zadání
Prověř SQLite store, schéma a migrace, transakce, obnovu po přerušení, integritu a tenant scoping. Oprav známé chyby persistence a migrations. Zajisti permanentní local-first Free Core bez billing, cloudu, remote license validation nebo povinných placených API. Přidej testy migrací, obnovy, izolace a exportu. Žádné destruktivní migrace.

## Povinná pravidla
- Pracuj pouze v této agentní větvi; integrační cíl je `worldcore-development`.
- Nikdy nepiš do `main` a nespouštěj GitHub Actions.
- Neprováděj force push, destruktivní migrace ani přepis práce jiných agentů.
- Zachovej permanentní local-first Free Core.
- Každá změna musí mít odpovídající unit/API/regression testy.
- Nevydávej test, který nebyl spuštěn, za úspěšný.
- Před PR zkontroluj diff proti aktuálnímu cíli a vyřeš konflikty.

## Výstup
1. Implementovaný kód a dokumentace.
2. Testy a přesné výsledky včetně prostředí.
3. Seznam změněných souborů a commit SHA.
4. Nevyřešené problémy a rizika.
5. Pull Request do `worldcore-development`.

**Poznámka:** tato větev a zadání samy o sobě agenta nespouštějí. Kód musí dodat aktivní vykonavatel / coding agent.
