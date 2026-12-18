# META-2800 – Security Requirements

## Hrozby a kontroly
- **Account takeover:** MFA podle rizika, rate limiting, detekce anomálií, bezpečná obnova účtu.
- **Session theft/replay:** krátká expirace, rotace refresh tokenů, revokace, audience/scope a ochrana proti replay.
- **Privilege escalation:** server-side policy, separation of duties, explicitní schválení citlivých operací.
- **Cross-tenant access:** tenant scope na každé vrstvě a negativní testy izolace.
- **Federation spoofing:** validace issuer, audience, podpisu, nonce, času a mapování claims.
- **Secret leakage:** žádná tajemství v repozitáři, logu, test fixture ani chybové zprávě.
- **Key compromise:** inventář, rotace, revokace, oddělené role a incident runbook.
- **Consent abuse:** přesný účel, rozsah, expirace, důkaz udělení a okamžitá revokace.
- **Audit tampering:** append-only evidence, integritní kontrola a oddělená záloha.

## Bezpečné defaulty
- Deny-by-default; neznámý stav není povolení.
- Bezpečné lokální režimy bez externích služeb.
- Žádné ukládání hesel v čitelné podobě; pouze standardní password hashing s parametry přizpůsobenými nasazení.
- Žádné vlastní kryptografické algoritmy.
- Privátní klíče mimo repozitář a mimo běžné logy.
- Žádné automatické přidělování administrátorských práv federovaným identitám.
- Při nedostupnosti policy, revocation list nebo důvěryhodného času se citlivá operace odmítne.

## Akceptační testy
- Přihlášení platné/neplatné identity, expirace a revokace relace.
- MFA a bezpečná obnova účtu.
- Cross-tenant a cross-organization negativní testy.
- Testy role escalation a separation of duties.
- Federace: chybný podpis, issuer, audience, nonce, clock skew a replay.
- Rotace a revokace klíče; ověření, že tajemství nejsou v logu.
- Souhlas/delegace: expirace, rozsah, odvolání a audit.
- Privacy export/erase workflow podle retenčních a právních omezení.
- Zátěžové a penetrační testy pouze v izolovaném testovacím prostředí.

## Omezení
Dokumentace není bezpečnostní certifikace, právní posouzení ani důkaz shody s konkrétní normou.
