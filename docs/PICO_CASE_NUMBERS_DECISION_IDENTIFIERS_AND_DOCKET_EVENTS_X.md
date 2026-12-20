# PICO — Spisové značky, identifikátory rozhodnutí a soudní události

**Účel:** Rozšíření rejstříku judikatury o přesnou evidenci spisových značek, čísel jednacích, ECLI, interních identifikátorů, procesních událostí a vazeb mezi instancemi.  
**Stav:** Datový a funkční návrh; nejde o potvrzení, že byly všechny značky staženy.

## 1. Co PICO eviduje

PICO nebude mít jen jednu kolonku „spisová značka“. Bude evidovat odděleně:

1. **Řízení / soudní věc** — procesní celek u konkrétního soudu.
2. **Spisovou značku** — označení řízení přesně tak, jak je uvedeno ve zdroji.
3. **Rozhodnutí** — konkrétní rozsudek, usnesení, nález nebo jiné rozhodnutí.
4. **Číslo jednací** — samostatné číslo dokumentu, pokud ho zdroj uvádí.
5. **ECLI** — evropský identifikátor konkrétního rozhodnutí, pokud byl přidělen.
6. **Zdrojový identifikátor** — ID z NALUS, databáze soudu, Justice.cz, datasetu nebo archivu.
7. **Archivní signaturu** — fond, inventární číslo, karton, spis, folio či jiný archivní údaj.
8. **Procesní událost** — podání, předložení, jednání, rozhodnutí, opravný prostředek nebo vrácení věci, pouze pokud je veřejně a oprávněně dostupné.

Jedno řízení může mít více rozhodnutí, více čísel jednacích a více instancí. Jedno rozhodnutí může mít více identifikátorů z různých zdrojů. Tyto entity se nesmějí sloučit do jednoho textového pole.

## 2. Spisová značka — uchování a rozklad

Každá značka musí mít:
- přesný původní zápis včetně mezer, lomítek, pomlček, diakritiky a velikosti písmen;
- normalizovaný vyhledávací tvar;
- soud a jurisdikci, ke kterým se vztahuje;
- rejstříkovou značku (např. T, C, P, Nc, Cdo, Tdo, A, As, Ads, Az, Afs, Af, K, Pl. ÚS, I. ÚS — pouze jako příklady, nikoli univerzální číselník);
- číslo senátu, pořadové číslo a rok, pokud je lze bezpečně rozpoznat;
- původní jazyk a systém značení;
- zdroj, přesné místo v dokumentu a stav ověření.

Parser nesmí používat jediný regulární výraz pro všechny soudy a historická období. Neznámý formát uloží beze změny do pole původní značky a označí ho k ručnímu rozboru.

## 3. Příklady formátů — pouze ilustrativní

Následující příklady ukazují, jak PICO uchová rozdílné formy. Nejde o tvrzení, že jde o skutečná rozhodnutí nebo že byly tyto záznamy importovány.

| Původní zápis | Rozpoznatelné části |
|---|---|
| `2 T 86/2016` | senát 2; rejstřík T; pořadové číslo 86; rok 2016 |
| `21 Cdo 1234/2020` | senát 21; rejstřík Cdo; pořadové číslo 1234; rok 2020 |
| `6 As 12/2021` | senát 6; rejstřík As; pořadové číslo 12; rok 2021 |
| `Pl. ÚS 1/20` | plénum; ÚS; pořadové číslo 1; rok v původním zápisu 20 |
| `II. ÚS 123/21` | senát II; ÚS; pořadové číslo 123; rok v původním zápisu 21 |

PICO zachová přesný originál. Normalizace může vytvořit pomocný klíč, ale nesmí přepsat zdrojovou značku ani automaticky rozšiřovat dvouciferný rok bez kontextu soudu a zdroje.

## 4. Číslo jednací, ECLI a další identifikátory

Každý identifikátor se ukládá jako samostatná položka:
- typ identifikátoru;
- původní hodnota;
- normalizovaná hodnota, pokud je bezpečná;
- vydávající instituce;
- vztah k řízení nebo konkrétnímu rozhodnutí;
- zdroj a důkaz;
- časová platnost identifikátoru, pokud relevantní.

ECLI nikdy nenahrazuje spisovou značku. Číslo jednací není automaticky totéž co spisová značka. Zdrojové ID není veřejná spisová značka.

## 5. Vazby mezi instancemi a rozhodnutími

PICO musí umět zaznamenat:
- prvoinstanční řízení a jeho rozhodnutí;
- odvolací řízení a rozhodnutí;
- dovolání, kasační stížnost, ústavní stížnost a další opravné prostředky;
- vrácení věci nižšímu soudu;
- nové rozhodnutí po zrušení;
- související řízení;
- spojení nebo vyloučení věcí, pokud to zdroj výslovně dokládá.

Každá vazba obsahuje typ vztahu, zdrojový důkaz, datum, jistotu a stav ověření. Podobná spisová značka sama o sobě vazbu nedokazuje.

## 6. Výsledný detail každého rozhodnutí

Uživatel uvidí:
- soud a jeho organizační úroveň;
- spisovou značku;
- číslo jednací;
- ECLI;
- datum vydání a datum zveřejnění;
- druh rozhodnutí;
- senát a soudce, jsou-li zveřejněni a jejich zpracování je přípustné;
- řízení a předchozí/následující instance;
- výrok;
- právní větu;
- odůvodnění;
- citované předpisy a rozhodnutí;
- originální dokument a zdroj;
- ověření a práva k datům.

## 7. Vyhledávání a hromadné rejstříky

Vyhledávání bude podporovat:
- přesnou spisovou značku;
- částečnou značku;
- rejstříkový kód;
- soud a senát;
- pořadové číslo a rok;
- ECLI;
- číslo jednací;
- zdrojové ID;
- archivní signaturu;
- kombinaci soudu, data a typu rozhodnutí.

Výsledný export bude obsahovat samostatné CSV/JSONL tabulky pro řízení, rozhodnutí, identifikátory, procesní události, vazby a zdrojové důkazy. Nebude vytvářet falešný seznam „všech spisů“, pokud zdroj poskytuje pouze zveřejněná rozhodnutí.

## 8. Zdroje a hranice úplnosti

Počáteční zdroje:
- Ministerstvo spravedlnosti — https://rozhodnuti.justice.cz/
- InfoSoud — https://infojednani.gov.cz/InfoSoud
- Nejvyšší správní soud — https://www.nssoud.cz/informace-pro-verejnost/otevrena-data-o-soudni-cinnosti
- Sbírka rozhodnutí Nejvyššího soudu — https://sbirka.nsoud.cz/
- NALUS — https://nalus.usoud.cz/
- CURIA — https://curia.europa.eu/
- HUDOC — https://hudoc.echr.coe.int/

InfoSoud je zdroj procesních informací, nikoli úplný archiv rozhodnutí nebo neveřejných spisů. PICO nebude obcházet přístupová omezení ani zveřejňovat neveřejné údaje účastníků. Veřejná dostupnost stránky sama o sobě nedokazuje právo na hromadné stahování a komerční redistribuci.

## 9. Kontrola úplnosti

Pro každý zdroj a rok se eviduje:
- počet nalezených řízení;
- počet nalezených spisových značek;
- počet rozhodnutí;
- počet čísel jednacích;
- počet ECLI;
- počet stažených dokumentů;
- počet unikátních řízení a rozhodnutí po deduplikaci;
- nevyřešené identifikátory;
- chybějící roky a soudy;
- duplicity a konflikty;
- právní stav a povolený způsob využití.

Nula v některé kategorii znamená „nezjištěno/importováno“, nikoli automaticky „neexistuje“.

## 10. Stav

Tento dokument a související schéma definují, jak PICO bude evidovat značky a identifikátory. Neznamenají, že byl proveden hromadný sběr. Potvrzený počet importovaných spisových značek a rozhodnutí z nově definované vrstvy zůstává 0, dokud nebude doložen importní protokol a zdrojové soubory.
