# META-2800 – Cost Register

| Oblast | Free/local výchozí varianta | Možný volitelný náklad | Ochrana nákladů |
|---|---|---|---|
| Identity Core | lokální databáze | spravovaná identity platforma | exportovatelná data |
| Authentication | lokální ověřování a standardní knihovny | externí MFA/SMS | žádné povinné SMS |
| Federation | open standardy, opt-in | enterprise IdP | bez lock-in |
| Authorization | lokální policy engine | spravované policy služby | lokální fallback deny |
| Key lifecycle | lokální vývojový klíč | HSM/KMS | žádná povinná cloud závislost |
| Secrets | environment/OS secret store pro lokální vývoj | vault služba | žádné tajemství v Git |
| Privacy | lokální evidence | compliance SaaS | export a retence |
| Audit/threat response | lokální append-only log | SIEM/SOC | limity objemu |

## Pravidla
- Free Core nevyžaduje placený IdP, SMS, KMS, HSM, SIEM ani cloud vault.
- Produkční provoz musí samostatně vyhodnotit bezpečnostní a regulatorní požadavky; lokální vývojové řešení není automaticky produkčně vhodné.
- Žádné automatické předplatné nebo placený fallback.
- Před připojením externí služby musí být známy ceny, datové toky, region, retenční pravidla a možnost odpojení.
- GitHub Actions nejsou potřebné pro lokální validaci této dokumentace.
