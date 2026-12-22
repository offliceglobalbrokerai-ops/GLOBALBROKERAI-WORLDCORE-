# Agent 10 — Global Readiness

**Cíl:** Release readiness, testování a provozní připravenost.

## Pracovní větev
`agents/agent-10-global-readiness-20261222`

## Zadání
Vytvoř lokální release test plan bez GitHub Actions. Ověř příkazy pro pytest, Ruff, frontend build, migrations, tenant isolation, secrets/dependencies, backup/restore a Termux smoke test. Testy skutečně spusť jen v dostupném prostředí; nikdy nevydávej napsané testy za spuštěné. Sepiš důkazy, blokery a release checklist. Žádné tvrzení o 8 miliardách uživatelů bez load testů.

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
