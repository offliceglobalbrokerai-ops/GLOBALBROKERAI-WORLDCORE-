# Agent 07 — PICO

**Cíl:** PICO jako bezpečná core služba.

## Pracovní větev
`agents/agent-07-pico-analytics-20261222`

## Zadání
Prověř tenant isolation pro všechny PICO routy a související historii, mazání a export. Zachovej deterministickou deskriptivní analytiku bez predikcí nebo rozhodování. Oprav chyby API/auth a přidej cross-tenant negativní testy, persistence testy a regresní testy. Nepřidávej zatím pokročilé analytické funkce.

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
