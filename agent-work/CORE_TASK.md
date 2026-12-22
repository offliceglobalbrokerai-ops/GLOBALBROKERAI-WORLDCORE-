# Agent 08 — Jurisdiction Registry

**Cíl:** Verzionovaný registr jurisdikcí.

## Pracovní větev
`agents/agent-08-jurisdictions-20261222`

## Zadání
Zajisti, aby jurisdikční registry byly verzované, měly zdroje, platnost, stav ověření a testy. Neoznačuj neověřené profily jako právně potvrzené. Ověř datovou integritu a bezpečné chování při chybějících/neověřených pravidlech. Jádro nesmí dělat právní rozhodnutí. Připrav jen bezpečné rozhraní pro další fázi.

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
