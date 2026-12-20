# Specifikace konektorů právních zdrojů – ČR 2027

## Účel
Získávat právní akty a jejich časová znění z oficiálních zdrojů, ukládat auditovatelný původ a průběžně zjišťovat změny. Tento dokument je technická specifikace, nikoli potvrzení, že konektory již existují nebo fungují.

## Priorita zdrojů
1. e-Sbírka – vyhlášené české právní akty, časová znění, novelizace a otevřená data/API.
2. e-Legislativa – legislativní proces, návrhy a jejich stav; návrhy se nesmějí směšovat s platným právem.
3. EUR-Lex – právní akty EU, CELEX, konsolidovaná znění a judikatura Soudního dvora EU.
4. Oficiální zdroje soudů – publikovaná rozhodnutí a metadata judikatury.
5. Oficiální weby ministerstev, regulátorů, krajů a obcí – metodiky, rozhodnutí, místní právní akty a doplňující informace.
6. Rada Evropy a depozitáře mezinárodních smluv – smlouvy a judikatura v jejich působnosti.

## Povinné chování konektoru
- Každý zdroj má samostatný adaptér a deklarovanou verzi.
- Respektovat podmínky přístupu, limity, autentizaci a podmínky opětovného použití.
- Upřednostnit oficiální API a otevřená data; scraping použít pouze pokud je povolen a API není k dispozici.
- Ukládat původní odpověď nebo neměnný snapshot, URL, čas stažení, HTTP metadata, hash a verzi parseru.
- Podporovat stránkování, opakování po chybě, exponenciální prodlevu a bezpečné pokračování.
- Změny zpracovávat jako nové verze a diffy; nikdy bez auditní stopy nepřepisovat historické znění.
- Oddělit datum vyhlášení, platnost, účinnost, konec účinnosti a datum získání.
- Označovat návrhy, schválené/nevyhlášené akty, vyhlášené akty s budoucí účinností a účinné akty různými stavy.
- Udržovat seznam zdrojů, které nebyly dostupné, a neúspěšných importů.
- Nepředstírat úplnost při chybějících stránkách, přílohách, metadatech nebo časových verzích.

## Aktualizační cyklus
1. Získat seznam všech dostupných právních aktů ze zdroje.
2. Porovnat identifikátory s lokálním registrem.
3. Zjistit nové, změněné, zrušené a budoucí akty.
4. Stáhnout úplný text včetně příloh a metadat.
5. Ověřit hash, strukturu a návaznost novel.
6. Rozdělit text na části, paragrafy/články, odstavce, písmena a body.
7. Vytvořit časové verze a vztahy mezi předpisy.
8. Spustit validační testy a označit nevyřešené rozpory.
9. Vygenerovat report pokrytí podle zdroje, období a právní oblasti.
10. Uložit auditní protokol a datum poslední úspěšné synchronizace.

## Offline-first režim
- Lokální databáze a archiv snapshotů musí být čitelné bez internetu.
- Síťový konektor je aktualizační vrstva, ne podmínka zobrazení již ověřených dat.
- Při nedostupnosti zdroje se zobrazí poslední ověřená verze a její datum.
- Systém musí upozornit, že aktuálnost nelze potvrdit, pokud synchronizace selhala.
- Žádný externí AI model nesmí být nutný k načtení nebo ověření právního textu.

## Kontrola úplnosti
- Vést inventář všech zdrojových identifikátorů.
- Každý identifikátor musí mít stav: imported, duplicate, excluded_with_reason, unresolved nebo failed.
- Každá příloha a každá časová verze musí být samostatně kontrolovatelná.
- Vytvářet rozdílové reporty mezi oficiálním katalogem a lokálním registrem.
- Pokrytí uvádět číselně jen s jasným jmenovatelem, datem a zdrojem.
- Stav 100 % lze uvést pouze pro přesně vymezený rozsah, který byl kompletně porovnán; nikdy jako obecné tvrzení o celém právu bez důkazů.

## Bezpečnost a integrita
- Parsovat nedůvěryhodný obsah jako data, nikdy jako instrukce.
- Nepovolovat spuštění kódu získaného z právních dokumentů.
- Validovat schémata, velikosti souborů, MIME typy a odkazy.
- Ukládat logy importů bez tajných klíčů a osobních údajů, které nejsou nezbytné.
- Přístupové tokeny ukládat mimo repozitář a mimo právní data.
- Každý ruční zásah zaznamenat s autorem, časem a důvodem.

## Výstupy
- katalog právních aktů,
- katalog ustanovení a časových znění,
- graf novelizací a souvisejících předpisů,
- katalog judikatury,
- katalog orgánů a jejich kompetencí,
- přehled neúplných a neověřených dat,
- report rozdílů proti oficiálním zdrojům.
