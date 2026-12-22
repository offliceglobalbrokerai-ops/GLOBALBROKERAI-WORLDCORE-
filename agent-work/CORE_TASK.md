# Agent 09 — Business OS

**Cíl:** Kompatibilita Business OS s jádrem.

## Pracovní větev
`agents/agent-09-business-os-20261222`

## Zadání
V této fázi nerozšiřuj 20 oblastí Business OS. Zmapuj existující služby a jejich závislosti na účtech, organizacích, rolích, tenant scope, auditu a API. Odstraň/označ nebezpečné neautorizované vstupy a vytvoř minimální integrační testy. Žádné platby ani produkční fakturace.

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
