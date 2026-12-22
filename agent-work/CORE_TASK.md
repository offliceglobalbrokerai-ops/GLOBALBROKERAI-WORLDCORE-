# Agent 04 — AI Orchestrator

**Cíl:** Řízení AI úloh a providerů.

## Pracovní větev
`agents/agent-04-ai-orchestrator-20261222`

## Zadání
Dokonči bezpečný orchestrator: explicitní provider routing, task lifecycle, atomic claims, crash recovery/leases, cancellation, bounded retries, timeouts a audit. Bez silent paid-provider fallback. Přidej lokální testy s fake providerem; live Ollama testy označ odděleně. Zajisti, že úlohy respektují tenant, capability a consent.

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
