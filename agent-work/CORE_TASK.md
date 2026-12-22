# Agent 02 — Kernel & Security

**Cíl:** Kernel, autorizace a bezpečnostní hranice.

## Pracovní větev
`agents/agent-02-kernel-security-20261222`

## Zadání
Dokonči kernel pro první stabilní WORLD CORE X: lifecycle, capability checks, authz na všech relevantních operacích, bezpečné chyby, audit, konfigurace a recovery. Prověř tenant context a legacy neomezené routy. Plugin/agent kód nikdy nespouštěj uvnitř API procesu; bez OS sandboxu fail closed. Přidej regresní a negativní testy. Zachovej Free Core.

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
