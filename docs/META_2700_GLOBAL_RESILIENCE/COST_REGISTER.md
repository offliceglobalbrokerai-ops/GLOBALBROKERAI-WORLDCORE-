# META-2700 – Cost Register

| Nákladová oblast | Bezplatná / lokální výchozí varianta | Možný budoucí náklad | Kontrola |
|---|---|---|---|
| Registry a policy | SQLite, lokální soubory | spravovaná DB | měřit objem a zálohy |
| Telemetrie a SLO | lokální metriky a otevřené formáty | monitoring infrastruktura | limity retence a kardinality |
| Incident workspace | lokální API a audit | týmový SaaS | exportovatelnost, opt-in |
| Zálohy | lokální šifrované kopie | off-site úložiště | oddělené účty a retenční limity |
| DR orchestrace | manuální runbooky | regionální infrastruktura | schválení před aktivací |
| Kapacita | lokální měření | cloud compute | kvóty a rozpočtové stropy |
| Evidence | SQLite/hash chain | WORM/object storage | integrita a cena retence |

## Pravidla
- Žádný placený provider není povinnou závislostí Free Core.
- Žádné automatické předplatné ani placený fallback.
- Před aktivací externí služby musí být známé ceny, limity, datové toky a možnost vypnutí.
- Náklady na produkční více-regionový provoz nelze odhadnout bez cílových SLO, objemu dat a geografického pokrytí.
- GitHub Actions nejsou součástí tohoto workflow; lokální kontrola nevyžaduje jejich spuštění.
