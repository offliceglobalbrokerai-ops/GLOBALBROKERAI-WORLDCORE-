# META-2700 – Security Requirements

## Základní bezpečnostní model
1. Deny-by-default a server-side autorizace každé operace.
2. Oddělení tenantů a regionů na úrovni dotazů i úložiště.
3. Nezávislé role: pozorovatel, incident commander, approver, operator, auditor.
4. Kritická změna vyžaduje schválení druhou oprávněnou osobou.
5. Žádné automatické failover rozhodnutí bez vyhodnocení jurisdikce a explicitní politiky.
6. Šifrování dat při přenosu a v klidu podle nasazovacího profilu.
7. Klíče a tajné údaje pouze v secrets manageru provozovatele; nikdy v repozitáři.
8. Audit všech schválení, odmítnutí, změn a přístupů k důkazům.

## Hrozby a mitigace
- **Cross-tenant leakage:** server-side tenant scoping, negativní testy a oddělené exporty.
- **Region escape:** allowlist regionů a jurisdikční policy gate; fail-closed.
- **Privilege escalation:** oddělení rolí, krátkodobá oprávnění a opětovné ověření před provedením.
- **Replay/duplicate actions:** idempotency key, event ID a expirace schvalovacího kontextu.
- **Evidence tampering:** append-only záznamy, hash chain a nezávislé zálohy.
- **Noisy neighbor / resource exhaustion:** kvóty, limity vstupů, backpressure a fair scheduling.
- **False recovery confidence:** pravidelné restore testy s měřením RPO/RTO a protokolem výsledku.

## Bezpečné výchozí nastavení
- Read-only režim.
- Failover, mazání záloh a změny routingu vypnuté.
- Žádné přímé shell příkazy z API.
- Žádné automatické spouštění infrastrukturních akcí.
- Neznámá jurisdikce nebo stav zálohy znamená blokaci kritické operace.
