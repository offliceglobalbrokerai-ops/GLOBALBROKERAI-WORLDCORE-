# Agent 01 — Chief Coordinator

**Cíl:** Řízení integrace a architektury.

## Pracovní větev
`agents/agent-01-coordination-20261222`

## Zadání
Proveď audit všech otevřených PR a deseti agentních větví. Urči jedinou integrační posloupnost pro worldcore-development. Zkontroluj duplicity, konflikty, závislosti a rozpory dokumentace. Nepřepisuj zdrojové moduly ostatních agentů. Vytvoř integrační matici: modul, vlastník, větev, závislosti, testy, stav, blokery. Navrhni pořadí slučování a seznam release blockerů.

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
