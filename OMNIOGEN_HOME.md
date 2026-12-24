# OMNIOGEN — HOME

> Trvalý vstupní bod pro práci na OMNIOGEN Kernelu. Otevírej tuto stránku jako první při každém pokračování.

## Hlavní panel
- [Kernel Control Center](frontend/src/KernelControlCenter.tsx)
- [Napojení aplikace](frontend/src/App.tsx)
- [Otevřít zdroj hlavního panelu na GitHubu](https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/blob/work/kernel-clickable-control-center-20261224/frontend/src/KernelControlCenter.tsx)

## Pracovní oblasti
| Oblast | Kde začít | Stav |
|---|---|---|
| Hlavní ovládací panel | `frontend/src/KernelControlCenter.tsx` | Implementován v kódu; běh proti lokálnímu API zatím neověřen |
| Integrace aplikace | `frontend/src/App.tsx` | Implementována v nalezené pracovní větvi |
| Moduly | Kernel Control Center → Moduly | UI obsahuje registraci, zapnutí, vypnutí a odebrání modulů |
| Oprávnění | Kernel Control Center → Oprávnění | UI obsahuje capability grants a revokaci |
| Konfigurace | Kernel Control Center → Konfigurace | UI obsahuje práci s JSON konfigurací |
| Audit a události | Kernel Control Center → Audit a události | UI obsahuje zobrazení auditních záznamů |
| Instalace a zálohy | Kernel Control Center → Instalace | UI obsahuje lokální profil a SQLite zálohu |
| Testy a opravy | `tests/` a `pyproject.toml` | Otevřené problémy v kolekci testů; viz níže |

## Aktuální výchozí větev
`work/kernel-clickable-control-center-20261224`

## Otevřené technické problémy z poslední diagnostiky
1. Chybějící Python balíček `referencing`, importovaný v `worldcore/contracts/loader.py`.
2. Parametrizace testů s `10**10000` v `tests/test_ai_worker_supervisor.py` způsobuje při automatickém generování ID problém s limitem převodu integeru na řetězec v Pythonu 3.14.
3. Kolize názvů testovacích modulů `tests/test_entitlements.py` a `tests/personal/test_entitlements.py` při pytest kolekci.

Tyto body jsou diagnostikované překážky, nikoli potvrzené opravy. Testy po opravě musí být znovu spuštěny.

## Pravidla práce
- Nepracovat na nesprávném projektu ani na náhodné větvi.
- Před změnou vždy ověřit aktuální obsah souborů a výchozí commit.
- Dokončovat skutečné funkce, ne pouze makety nebo reporty.
- Nevydávat stav za ověřený bez spuštění příslušných testů.
- Nepřidávat GitHub Actions workflow.
- Každou dokončenou změnu zapsat sem: datum, soubory, commit, testy a zbývající blokace.

## Záznam práce
| Datum | Změna | Commit / testy |
|---|---|---|
| 2026-12-24 | Založen trvalý rozcestník OMNIOGEN HOME z větve s Kernel Control Center. | Větev `docs/omniogen-home-20261224`; ověření běhu aplikace a testů čeká. |

## Přímé odkazy
- [Pracovní větev s panelem](https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/tree/work/kernel-clickable-control-center-20261224)
- [Tato dokumentační větev](https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/tree/docs/omniogen-home-20261224)
