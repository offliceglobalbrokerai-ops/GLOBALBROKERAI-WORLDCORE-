# Agent 05 — AI Personal X

**Cíl:** Osobní asistent – pouze základní integrace s jádrem.

## Pracovní větev
`agents/agent-05-ai-personal-20261222`

## Zadání
V této fázi nebuduj nové komerční funkce. Prověř, že Personal X bezpečně používá account/session, consent, orchestrator a audit jádra. Consent nesmí být zaměněn za aktivní OAuth spojení. Nedokončené OAuth/token storage/provider adaptéry jasně označ jako nepodporované. Přidej integrační testy a zachovej opt-in.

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
