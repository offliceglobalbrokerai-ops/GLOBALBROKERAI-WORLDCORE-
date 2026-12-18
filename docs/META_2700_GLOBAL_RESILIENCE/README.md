# META-2700 – Global Resilience & Continuity

**Rozsah:** META-2701 až META-2710.  
**Status:** DOCUMENTED – návrhová specifikace; implementace, testy a nasazení nejsou tímto zápisem potvrzeny.

## Účel
Definovat bezpečnou provozní vrstvu pro globální platformu: regionální buňky, směrovací pravidla, závislosti, SLO, incidenty, zálohy, obnovu po havárii, kapacitu a důkazní stopu.

## Moduly
- **META-2701 – Global Resilience Control Plane:** Jednotný řídicí přehled dostupnosti služeb, regionálních buněk, závislostí a provozních rizik. Neprovádí automatické zásahy bez schválené politiky.
- **META-2702 – Regional Cell Registry:** Verzovaný registr regionálních buněk, jejich jurisdikce, datových hranic, kapacit, vlastníků a provozních stavů.
- **META-2703 – Global Traffic Policy Engine:** Vyhodnocuje deklarované směrovací politiky podle regionu, rezidence dat, dostupnosti a smluvních omezení; nikdy nepřesměruje data do nepovolené jurisdikce.
- **META-2704 – Service Dependency Graph:** Udržuje verzovaný graf služeb, API, databází, front, externích integrací a kritických závislostí včetně vlastníků.
- **META-2705 – Resilience SLO Registry:** Eviduje schválené SLI/SLO, rozpočty chyb, měřicí okna a výjimky pro jednotlivé služby a regiony.
- **META-2706 – Incident Command Workspace:** Poskytuje řízený prostor pro klasifikaci incidentů, role, časovou osu, rozhodnutí, důkazy a následné úkoly.
- **META-2707 – Backup and Restore Governance:** Spravuje zásady záloh, retenční třídy, šifrování, oddělení oprávnění a doložené testy obnovy.
- **META-2708 – Disaster Recovery Orchestrator:** Koordinuje schválené scénáře obnovy, kontrolní brány, pořadí služeb a lidské potvrzení před přepnutím provozu.
- **META-2709 – Capacity and Cost Guard:** Sleduje kapacitní limity, kvóty, nákladové rozpočty a noisy-neighbor signály; při nejistotě omezuje nové zatížení bezpečně.
- **META-2710 – Operational Evidence Ledger:** Uchovává neměnné odkazy na provozní důkazy, změny, incidenty, schválení, testy obnovy a auditní exporty.

## Soubory
- `MODULES/` – deset samostatných specifikací.
- `DEPENDENCY_MAP.md` – pořadí a vazby.
- `API_DATA_CONTRACTS.md` – společné kontrakty a pravidla kompatibility.
- `SECURITY_REQUIREMENTS.md` – společné bezpečnostní brány.
- `COST_REGISTER.md` – nákladové položky a bezplatné výchozí varianty.
- `IMPLEMENTATION_STATUS.md` – oddělení dokumentace, implementace, testů a nasazení.

## Globální pravidla
- Free Core nesmí záviset na placeném hostingu, externím AI API ani vzdáleném licenčním ověřování.
- Žádné automatické přepnutí regionu nesmí porušit datovou rezidenci nebo jurisdikční pravidla.
- Zálohy nejsou považovány za ověřené, dokud není doložen test obnovy.
- Disaster recovery a změny infrastruktury vyžadují schválení a audit.
- Všechny moduly začínají v režimu read-only / návrhovém režimu.

## Stav
Pouze dokumentační návrh. Žádný z deseti modulů není tímto zápisem označen jako implementovaný, otestovaný nebo nasazený.
