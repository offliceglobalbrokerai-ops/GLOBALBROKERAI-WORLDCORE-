# META-2900 – Security Requirements

## Hlavní hrozby
- Cross-tenant data leakage: vynucení tenant scope v každé query a negativní testy.
- Poisoned ingestion: validace, karanténa, limity a kontrola původu.
- Schema confusion: podepsané/verzované schéma a odmítnutí nekompatibilních payloadů.
- Unauthorized discovery: filtrace výsledků před jejich zpřístupněním.
- Data exfiltration: klasifikace, DLP kontroly, limity exportu a audit.
- Lineage tampering: integritní ochrana provenience a append-only audit.
- Stream overload: backpressure, quotas, circuit breakers a dead-letter queue.
- Jurisdiction violation: regionální policy před uložením, replikací i exportem.

## Bezpečné defaulty
- Deny-by-default; neznámá klasifikace/jurisdikce znamená karanténu nebo odmítnutí.
- Šifrování při přenosu a v úložišti podle možností cílového nasazení.
- Minimalizace osobních údajů a účelové omezení.
- Žádné produkční datasety, tokeny ani klíče v repozitáři a test fixtures.
- AI výstup musí nést zdroje, čas, verzi a míru nejistoty, pokud je dostupná.
- Externí konektory mají minimální oprávnění a explicitní opt-in.

## Akceptační testy
- Izolace tenantů při ingestu, vyhledávání, exportu i grafových dotazech.
- Neplatná schémata, duplicitní importy, poison payload a karanténa.
- Retence, výmaz, legal hold a regionální omezení.
- Lineage integrity a reprodukovatelnost transformace.
- Backpressure, výpadek zdroje, retry a obnova streamu.
- Ověření, že vyhledávání neprozradí nepřístupné záznamy.
- Zátěžové testy v izolovaném prostředí.
