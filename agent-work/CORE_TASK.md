# Agent 06 — Plugin Hub

**Cíl:** Manifesty, oprávnění a bezpečná správa pluginů.

## Pracovní větev
`agents/agent-06-plugin-hub-20261222`

## Zadání
Dokonči plugin lifecycle, manifest/schema validation, integrity, dependency checks, grants a audit. Instalace balíčku nesmí spouštět jeho kód. Runtime execution musí být vypnutý/fail-closed, dokud není nezávisle ověřen OS sandbox s limity a izolací. Přidej adversarial archive/manifest testy, upgrade/rollback návrh a dokumentaci.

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
