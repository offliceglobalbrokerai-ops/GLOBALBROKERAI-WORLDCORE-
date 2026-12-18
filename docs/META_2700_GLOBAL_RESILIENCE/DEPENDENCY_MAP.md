# META-2700 – Dependency Map

## Závislostní pořadí
1. **META-2702 Regional Cell Registry** – autoritativní identifikace regionálních buněk.
2. **META-2704 Service Dependency Graph** – mapování kritických služeb a vazeb.
3. **META-2703 Global Traffic Policy Engine** – vyhodnocení přípustného směrování; závisí na 2702 a jurisdikčních politikách.
4. **META-2705 Resilience SLO Registry** – definice měřitelných cílů a prahů.
5. **META-2709 Capacity and Cost Guard** – kvóty a kapacitní signály; závisí na 2704 a 2705.
6. **META-2706 Incident Command Workspace** – řízení incidentů; závisí na identitě, auditu, 2704 a 2705.
7. **META-2707 Backup and Restore Governance** – zásady záloh a důkazy obnovy.
8. **META-2708 Disaster Recovery Orchestrator** – koordinace obnovy; závisí na 2702, 2703, 2704, 2706 a 2707.
9. **META-2710 Operational Evidence Ledger** – sjednocení důkazů ze všech modulů.
10. **META-2701 Global Resilience Control Plane** – souhrnná read-only vrstva; závisí na všech předchozích modulech.

## Kritické systémové závislosti
- Identity/session management a server-side RBAC.
- Tenant isolation pro API, úlohy, soubory a exporty.
- Registry jurisdikcí a datové rezidence.
- Kernel audit journal nebo ekvivalentní append-only evidence store.
- Verzionovaná konfigurace a bezpečný deployment proces.

## Zakázané cykly a skryté vazby
- Regionální směrování nesmí samo měnit jurisdikční klasifikaci.
- SLO registry nesmí být zdrojem pravdy pro identitu ani oprávnění.
- Evidence ledger nesmí měnit původní záznamy; ukládá jejich otisky a odkazy.
- Control Plane je agregátor stavu, nikoli privilegovaný bypass autorizace.
