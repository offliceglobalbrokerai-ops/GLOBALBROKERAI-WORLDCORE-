# Importní pipeline a kontrola úplnosti právního registru ČR

## 1. Cíl
Zajistit reprodukovatelný import právních aktů, všech jejich znění, příloh a vztahů z oficiálních zdrojů. Pipeline musí prokázat, co bylo převzato, co chybí a co nebylo možné ověřit.

## 2. Zdroje a technická omezení
- e-Sbírka OpenData: primární hromadný zdroj; dokumentace popisuje 43 datových sad a JSON-LD distribuce.
- e-Sbírka REST API: změnové dotazy a získávání detailů; vyžaduje registraci a klíč v HTTP hlavičce `esel-api-access-key`.
- e-Legislativa: návrhy a legislativní procesy; návrh se nikdy nesmí považovat za účinný předpis.
- EUR-Lex: právní akty EU a konsolidovaná znění.
- Oficiální soudní databáze: judikatura a metadata rozhodnutí.
- Krajské a obecní zdroje: místní právní akty.

API e-Sbírky: `https://api.e-sbirka.gov.cz`
API e-Legislativy: `https://api.e-legislativa.gov.cz`

Přístupový klíč se nesmí ukládat do repozitáře, logů ani exportovaných dat. Musí být poskytnut přes lokální konfiguraci/secret store.

## 3. Zásadní datum nasazení
Ministerstvo vnitra uvádí, že do 15. 1. 2027 se mohou měnit identifikátory fragmentů a struktura dat a doporučuje produkční napojení externích služeb až po tomto datu. Proto:
- před 15. 1. 2027: vývoj adaptéru, testování na vzorcích, validace parserů, importní dry-run;
- od 15. 1. 2027: znovu načíst aktuální OpenAPI a dokumentaci, provést kompatibilitní testy a teprve poté povolit produkční synchronizaci;
- po každé změně schématu: zastavit zápis nevalidních dat, uložit chybu a vyžádat aktualizaci adaptéru.

## 4. Fáze pipeline
1. SOURCE_DISCOVERY – načíst katalog datasetů, distribucí, API operací a licenčních/přístupových podmínek.
2. MANIFEST – uložit zdrojový manifest, datum, verzi schématu a checksum.
3. ENUMERATION – získat všechny dostupné identifikátory aktů a znění.
4. SNAPSHOT – archivovat původní payload beze změny.
5. PARSE – parsovat JSON-LD/XML/PDF/HTML do normalizovaného modelu.
6. NORMALIZE – sjednotit identifikátory, typy aktů, data a jazyk.
7. PROVISION_SPLIT – rozdělit dokument na části, hlavy, díly, paragrafy/články, odstavce, písmena, body a přílohy.
8. TEMPORAL_MODEL – propojit jednotlivá znění s intervaly účinnosti a platnosti.
9. AMENDMENT_GRAPH – sestavit vazby novelizující akt → měněný akt → konkrétní ustanovení.
10. RECONCILE – porovnat zdrojové identifikátory a lokální identifikátory oběma směry.
11. VALIDATE – ověřit povinná pole, hash, strukturu, úplnost příloh a časové návaznosti.
12. PUBLISH – zpřístupnit pouze validované záznamy; neúplné označit a zobrazit varování.
13. REPORT – vytvořit report pokrytí, chyb, duplicit a nevyřešených položek.

## 5. Změnová synchronizace
- Ukládat poslední úspěšný časový watermark každého zdroje.
- Načítat nové, změněné, depublikované a zrušené záznamy podle podporovaných operací API.
- Změnové dotazy opakovat s překryvem časového intervalu, aby se předešlo ztrátě změny na hranici watermarku.
- Deduplicitně zpracovat opakované výsledky.
- Po každém běhu provést kontrolní dotaz na poslední známé období.
- Při výpadku nesmazat ani nepřepsat poslední ověřený snapshot.

## 6. Kontroly úplnosti
Pro každý zdroj vytvořit množinu identifikátorů S a lokální množinu L.
- S minus L = záznamy chybějící v lokální databázi.
- L minus S = lokální záznamy, které zdroj již nevrací; musí se vysvětlit, nikoli automaticky smazat.
- S průběžně rozdělit na imported, duplicate, excluded_with_reason, unresolved a failed.
- Pro každý akt ověřit dostupnost všech časových verzí, ustanovení a příloh.
- Počty vykazovat s časem, rozsahem zdroje a pravidly deduplikace.

## 7. Povinné testy
- JSON-LD validace a neznámé vlastnosti.
- Zachování diakritiky a přesného textu.
- Stabilita identifikátorů a ELI.
- Správné řazení časových verzí.
- Účinnost novel až od správného data.
- Zrušený akt vs. historické znění.
- Budoucí účinnost.
- Přechodná ustanovení.
- Přílohy a tabulky.
- Duplicitní import.
- Opakovaný běh bez změny dat.
- Obnova po přerušení.
- Chybný nebo neúplný zdrojový payload.
- Změna OpenAPI schématu.
- Kontrola zdrojových záznamů, které nebyly namapovány.

## 8. Bezpečné zveřejnění odpovědí
Právní odpověď smí používat pouze ustanovení, jejichž zdroj, verze a účinnost jsou známé. Pokud zdroj není aktuálně synchronizován, zobrazit datum posledního ověření a upozornění. Pokud jsou zdroje rozporné nebo chybí příloha, systém nesmí odhadovat.

## 9. Výstupy
- source_manifest.json
- legal_act_catalog
- provision_catalog
- temporal_versions
- amendment_graph
- source_reconciliation_report
- import_failures
- coverage_matrix
- validation_report
- audit_log
