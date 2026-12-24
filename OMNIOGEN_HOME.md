# OMNIOGEN — HOME

> Trvalý vstupní bod pro práci na OMNIOGEN Kernelu. Otevírej tuto stránku jako první při každém pokračování.

## Hlavní panel
- [Kernel Control Center](frontend/src/KernelControlCenter.tsx)
- [Napojení aplikace](frontend/src/App.tsx)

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
| Testy a opravy | `tests/` a `pyproject.toml` | Otevřené problémy v kolekci testů |

## Výchozí pracovní větev
`work/kernel-clickable-control-center-20261224`

## Otevřené technické problémy z diagnostiky 24. 12. 2026
1. Chybějící Python balíček `referencing`, importovaný v `worldcore/contracts/loader.py`.
2. Parametrizace testů s `10**10000` v `tests/test_ai_worker_supervisor.py` vyvolává problém při automatickém generování ID v Pythonu 3.14.
3. Kolize názvů testovacích modulů `tests/test_entitlements.py` a `tests/personal/test_entitlements.py` při pytest kolekci.

Jde o diagnostikované překážky, nikoli potvrzené opravy. Testy po opravě musí být znovu spuštěny.

## Pravidla práce
- Před každou změnou ověřit aktuální obsah souborů a výchozí commit.
- Dokončovat skutečné funkce, ne pouze makety nebo reporty.
- Neoznačovat nic za ověřené bez spuštění příslušných testů.
- Nepřidávat GitHub Actions workflow.
- Každou dokončenou změnu zaznamenat níže.

## Záznam práce
| Datum | Změna | Commit / testy |
|---|---|---|
| 2026-12-24 | Vytvořen trvalý rozcestník OMNIOGEN HOME. | Záznam v commitu tohoto souboru; běh aplikace a testů čeká. |
| 2026-12-24 | Opraveny tři známé překážky kolekce: přímá závislost `referencing`, explicitní ID extrémních pytest parametrů a `import_mode = "importlib"` kvůli duplicitním názvům testů. | Commity `335b614`, `2f9002c`; čeká na spuštění testů v lokálním Termux/Ubuntu. |

## Přímé odkazy
- [Otevřít hlavní panel](frontend/src/KernelControlCenter.tsx)
- [Otevřít integraci aplikace](frontend/src/App.tsx)
- [Otevřít pracovní větev](https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/tree/work/kernel-clickable-control-center-20261224)


## První funkce – přihlášení a autorizace operátora (2026-12-24)
- Přihlašovací formulář používá skutečné endpointy `POST /auth/login`, `POST /auth/mfa/verify`, `GET /auth/me` a `POST /auth/logout`.
- Token relace je uložen pouze v `sessionStorage`; API klient jej posílá jako Bearer token.
- Doplněn samostatný stav pro přihlášený účet bez oprávnění Kernel operátora. Při serverové odpovědi 403 `Kernel operator permission required` panel zobrazí jasné odmítnutí a nepředstírá načtený administrátorský přístup.
- Oprávnění operátora je nadále ověřováno serverem přes `WORLDCORE_KERNEL_ADMINS`; frontend ho nemůže udělit.
- Změna commitem `636a85d`. Automatické build/testy frontendové části a živé přihlášení zatím nejsou spuštěné; funkce proto není označena jako otestovaná ani nasazená.
