import { useMemo, useState } from "react";

type Node = {
  id: string;
  name: string;
  purpose: string;
  inputs: string;
  outputs: string;
  settings: string[];
  checks: string[];
  children: Node[];
};

const leaf = (id: string, name: string, parent: string): Node => ({
  id, name,
  purpose: `${name} provádí konkrétní operaci v rámci ${parent}. Její odpovědnost je omezena na uvedený krok a nesmí obcházet nadřazená oprávnění.`,
  inputs: "Identifikátor požadavku, vstupní data rodičovské funkce, kontext a příslušná pravidla.",
  outputs: "Strukturovaný výsledek, stav operace, čas vykonání a diagnostická metadata.",
  settings: ["Aktivace/deaktivace funkce", "Režim validace a limit operace", "Úroveň protokolování a uchování historie"],
  checks: ["Validace vstupního schématu", "Kontrola oprávnění a limitů", "Audit výsledku a chybového stavu"],
  children: []
});

const branch = (id: string, name: string, purpose: string, groups: [string, string, string][]): Node => ({
  id, name, purpose,
  inputs: "Požadavek nadřazené části, identita volajícího, metadata, kontext a nakonfigurovaná omezení.",
  outputs: "Verzovaný strukturovaný výsledek, stav, diagnostika a návazný identifikátor.",
  settings: ["Povolení funkce a rozsah její působnosti", "Limity, časové lhůty a politika opakování", "Auditní režim a retenční nastavení"],
  checks: ["Kontrola schématu a úplnosti", "Kontrola oprávnění, ochrany dat a limitů", "Test chybových stavů a obnovy"],
  children: groups.map((g, i) => ({
    id: `${id}.${i + 1}`, name: g[0], purpose: g[1],
    inputs: "Vstupní data z rodičovské funkce a její nastavení.",
    outputs: "Výsledek dílčí operace s identifikátorem a stavem.",
    settings: ["Režim provedení", "Limit a validační pravidla", "Protokolování a audit"],
    checks: ["Validace vstupů", "Kontrola přístupu", "Kontrola výsledku"],
    children: g[2].split("|").map((label, j) => leaf(`${id}.${i + 1}.${j + 1}`, label, g[0]))
  }))
});

const a11Areas: [string, string, string[]][] = [
  ["Request Intake Engine","Přijímá, normalizuje a eviduje požadavky.",["Příjem požadavku","Normalizace požadavku","Evidence požadavku"]],
  ["Task Classification Engine","Určuje typ, složitost, prioritu a potřebné schopnosti úkolu.",["Rozpoznání typu úkolu","Vyhodnocení složitosti","Určení požadovaných schopností"]],
  ["Task Planning Engine","Rozkládá úkol na kroky, závislosti a plán vykonání.",["Rozklad na podúkoly","Stanovení závislostí","Sestavení plánu"]],
  ["Model Selection Engine","Vybírá model podle schopností, dostupnosti a pravidel.",["Porovnání schopností","Vyhodnocení kandidátů","Potvrzení výběru modelu"]],
  ["Model Routing Engine","Předává požadavky na povolené cílové modely a trasy.",["Výběr cílové trasy","Předání požadavku","Evidence směrování"]],
  ["Context & Prompt Engine","Sestavuje kontext a instrukce pro vykonání.",["Sběr relevantního kontextu","Sestavení promptu","Validace kontextu a promptu"]],
  ["Execution Engine","Provádí schválené kroky a eviduje jejich průběh.",["Příprava vykonání","Spuštění operace","Uložení výsledku vykonání"]],
  ["Multi-Model Coordination Engine","Koordinuje více modelů a konsoliduje jejich výstupy.",["Rozdělení rolí modelů","Synchronizace výsledků","Konsolidace výstupů"]],
  ["Output Validation Engine","Ověřuje formát, úplnost, konzistenci a soulad výstupu.",["Validace formátu","Validace obsahu","Rozhodnutí o přijetí výstupu"]],
  ["Fallback & Recovery Engine","Řídí bezpečné náhradní postupy a obnovu.",["Detekce selhání","Volba náhradního postupu","Obnova stavu"]],
  ["Cost & Usage Control Engine","Měří spotřebu a prosazuje limity využití.",["Měření spotřeby","Výpočet nákladů","Kontrola rozpočtu a kvót"]],
  ["Monitor & Telemetry Engine","Sleduje stav, výkon, události a diagnostiku.",["Sběr metrik","Trasování a logování","Detekce anomálií"]],
  ["Policy & Permission Gate","Povoluje nebo zamítá operace podle identity a politik.",["Vyhodnocení identity","Kontrola oprávnění","Záznam rozhodnutí"]],
  ["Result Delivery Engine","Bezpečně předává ověřené výsledky cílovému příjemci.",["Výběr cílového příjemce","Formátování výsledku","Potvrzení doručení"]]
];

const a1Sections: [string, string, string, [string,string,string][]][] = [
  ["A1.1","AI Orchestrator Engine","Řídí celý životní cyklus požadavku a spolupráci orchestrátoru.",[]],
  ["A1.2","Model Registry","Evidence modelů, jejich verzí, schopností a provozních metadat.",[["Registrace modelů","Založení a identifikace modelu.","Vytvoření záznamu|Přiřazení poskytovatele|Přiřazení stabilního ID"],["Metadata modelů","Popis schopností, limitů a licenčních údajů.","Evidence schopností|Evidence limitů|Evidence licence"],["Životní cyklus modelu","Řízení stavu modelu v registru.","Aktivace modelu|Aktualizace verze|Vyřazení modelu"]]],
  ["A1.3","External AI Models","Bezpečné připojení a správa externích modelových poskytovatelů.",[["Konektory poskytovatelů","Zajišťují komunikační adaptéry.","Konfigurace konektoru|Autentizace spojení|Kontrola dostupnosti"],["Externí rozhraní modelů","Převádí interní a externí datové formáty.","Převod požadavku|Převod odpovědi|Kontrola kompatibility"],["Správa poskytovatelů","Řídí povolení a stav poskytovatelů.","Registrace poskytovatele|Aktivace připojení|Odpojení poskytovatele"]]],
  ["A1.4","Model Selection","Vybírá nejvhodnější povolený model pro konkrétní úkol.",[["Porovnání schopností","Porovnává požadavky úkolu s profilem modelu.","Načtení profilu|Porovnání schopností|Výpočet vhodnosti"],["Pravidla výběru","Uplatňuje priority a omezení výběru.","Načtení pravidel|Vyhodnocení priorit|Uplatnění omezení"],["Ověření výběru","Kontroluje, zda lze model skutečně použít.","Kontrola dostupnosti|Kontrola oprávnění|Potvrzení kandidáta"]]],
  ["A1.5","Model Routing","Směruje požadavek na vybraný model nebo poskytovatele.",[["Správa tras","Udržuje povolené cílové trasy.","Registrace trasy|Nastavení priority|Kontrola stavu trasy"],["Směrování požadavků","Předává požadavky cílovému rozhraní.","Příprava požadavku|Předání cíli|Záznam předání"],["Obnova směrování","Řeší nedostupnost cílové trasy.","Detekce nedostupnosti|Volba alternativy|Ověření nové trasy"]]],
  ["A1.6","Task Orchestration","Rozkládá, plánuje a řídí stav úkolů.",[["Rozklad úkolů","Rozděluje zadání na dílčí jednotky.","Identifikace kroků|Vytvoření podúkolů|Kontrola úplnosti"],["Plánování úkolů","Určuje pořadí a paralelismus.","Stanovení pořadí|Plán paralelních kroků|Přiřazení priorit"],["Řízení stavu úkolů","Udržuje životní cyklus úkolu.","Založení stavu|Přechod stavu|Uzavření úkolu"]]],
  ["A1.7","Multi-Agent Coordination","Koordinuje specializované agenty a jejich výsledky.",[["Registr agentů","Eviduje agenty a jejich schopnosti.","Registrace agenta|Evidence schopností|Kontrola dostupnosti"],["Koordinace agentů","Přiděluje práci a synchronizuje agenty.","Přidělení úkolu|Synchronizace|Řešení závislostí"],["Kontrola výsledků agentů","Porovnává a slučuje výsledky.","Porovnání výstupů|Detekce rozporů|Konsolidace výsledku"]]],
  ["A1.8","Prompt Management","Spravuje šablony, sestavení a validaci promptů.",[["Registr promptů","Eviduje šablony a jejich verze.","Registrace šablony|Verzování|Vyhledání šablony"],["Sestavení promptu","Sestavuje instrukce z povolených částí.","Výběr šablony|Vložení proměnných|Sestavení instrukcí"],["Validace promptu","Kontroluje formát a konfliktní instrukce.","Kontrola formátu|Detekce konfliktů|Bezpečnostní kontrola"]]],
  ["A1.9","Context Management","Získává, třídí a chrání kontext pro úkol.",[["Sběr kontextu","Získává oprávněně dostupné relevantní údaje.","Výběr zdrojů|Načtení kontextu|Evidence původu"],["Zpracování kontextu","Třídí a prioritizuje kontext.","Odstranění duplicit|Klasifikace údajů|Prioritizace"],["Ochrana kontextu","Uplatňuje oprávnění a ochranu dat.","Kontrola přístupu|Redakce citlivých údajů|Řízení retence"]]],
  ["A1.10","AI Workflow Engine","Definuje a vykonává opakovatelné AI pracovní postupy.",[["Definice workflow","Popisuje kroky, podmínky a návaznosti.","Definice kroků|Definice podmínek|Verzování workflow"],["Vykonání workflow","Provádí kroky pracovního postupu.","Spuštění workflow|Vykonání kroku|Předání mezi kroky"],["Řízení workflow","Umožňuje řízení a obnovu běhu.","Pozastavení|Pokračování|Ukončení a obnova"]]],
  ["A1.11","Output Validation","Ověřuje správnost a přijatelnost výsledků.",[["Validace formátu","Kontroluje strukturu a povinná pole.","Kontrola schématu|Kontrola typů|Kontrola povinných polí"],["Validace obsahu","Kontroluje obsahovou úplnost a konzistenci.","Kontrola úplnosti|Kontrola konzistence|Kontrola zadání"],["Uvolnění výstupu","Rozhoduje o přijetí nebo odmítnutí.","Vyhodnocení pravidel|Záznam chyb|Uvolnění výsledku"]]],
  ["A1.12","Fallback & Recovery","Zajišťuje řízené náhradní postupy a obnovu.",[["Detekce selhání","Rozpoznává a klasifikuje chyby.","Zachycení chyby|Klasifikace chyby|Evidence selhání"],["Náhradní postupy","Volí bezpečnou povolenou alternativu.","Výběr alternativy|Kontrola oprávnění|Spuštění fallbacku"],["Obnova","Obnovuje přerušené úkoly a jejich stav.","Načtení checkpointu|Obnova stavu|Kontrola duplicit"]]],
  ["A1.13","AI Cost Optimization","Měří a optimalizuje spotřebu a náklady AI.",[["Měření využití","Sbírá spotřební údaje.","Měření tokenů|Měření výpočetního času|Evidence volání"],["Optimalizace nákladů","Hledá úspornější povolené provedení.","Porovnání variant|Výběr efektivní trasy|Vyhodnocení úspory"],["Rozpočty a limity","Uplatňuje limity využití.","Nastavení rozpočtu|Kontrola kvót|Upozornění na limit"]]],
  ["A1.14","AI Performance Monitor","Sleduje rychlost, dostupnost, kvalitu a provozní výkon.",[["Měření výkonu","Sbírá provozní metriky.","Měření latence|Měření úspěšnosti|Měření dostupnosti"],["Analýza výkonu","Vyhodnocuje odchylky a trendy.","Analýza trendů|Detekce zpomalení|Vyhodnocení kvality"],["Výkonnostní reporty","Připravuje přehledy a výstrahy.","Sestavení reportu|Historie výkonu|Generování výstrah"]]]
];

const a1Nodes: Node[] = a1Sections.map(([id,name,purpose,groups]) => {
  const children = id === "A1.1"
    ? a11Areas.map(([area,description,ops], index) => ({
        id: `A1.1.${index + 1}`, name: area, purpose: description,
        inputs: "Požadavek, metadata, kontext a výstup předchozí fáze.",
        outputs: "Strukturovaný výsledek fáze, stav a identifikátor.",
        settings: ["Zapnutí/vypnutí oblasti", "Pravidla, limity a časové lhůty", "Úroveň auditu a monitoringu"],
        checks: ["Kontrola vstupů a schématu", "Kontrola oprávnění a bezpečnosti", "Kontrola výstupu a chyb"],
        children: ops.map((op, opIndex) => ({
          id: `A1.1.${index + 1}.${opIndex + 1}`, name: op,
          purpose: `${op} je konkrétní operace oblasti ${area}. ${description}`,
          inputs: "Data a stav předchozí operace, identifikátor úkolu a pravidla oblasti.",
          outputs: "Výsledek operace, nový stav a auditní metadata.",
          settings: ["Režim operace", "Parametry a limity", "Validace a protokolování"],
          checks: ["Vstupní validace", "Ověření oprávnění", "Kontrola výsledku"],
          children: [
            leaf(`A1.1.${index + 1}.${opIndex + 1}.1`, `Konfigurace – ${op}`, area),
            leaf(`A1.1.${index + 1}.${opIndex + 1}.2`, `Validace – ${op}`, area),
            leaf(`A1.1.${index + 1}.${opIndex + 1}.3`, `Audit a výsledek – ${op}`, area)
          ]
        }))
      }))
    : groups.map((g,i) => ({
        id: `${id}.${i + 1}`, name: g[0], purpose: g[1],
        inputs: "Metadata a data nadřazené funkce.",
        outputs: "Dílčí výsledek a provozní stav.",
        settings: ["Aktivace oblasti", "Parametry a limity", "Auditní nastavení"],
        checks: ["Kontrola vstupů", "Kontrola oprávnění", "Kontrola výsledku"],
        children: g[2].split("|").map((op,j) => ({
          id: `${id}.${i + 1}.${j + 1}`, name: op,
          purpose: `${op} realizuje dílčí odpovědnost oblasti ${g[0]}.`,
          inputs: "Vstupní data, nastavení oblasti a identifikátor operace.",
          outputs: "Výsledek, stav a diagnostická metadata.",
          settings: ["Režim provedení", "Limit a pravidla validace", "Protokolování"],
          checks: ["Validace dat", "Kontrola oprávnění", "Kontrola výsledku"],
          children: [
            leaf(`${id}.${i + 1}.${j + 1}.1`, `Nastavení – ${op}`, g[0]),
            leaf(`${id}.${i + 1}.${j + 1}.2`, `Ověření – ${op}`, g[0]),
            leaf(`${id}.${i + 1}.${j + 1}.3`, `Evidence – ${op}`, g[0])
          ]
        }))
      }));
  return {
    id, name, purpose,
    inputs: "Požadavek orchestrátoru, kontext a pravidla CORE 1.",
    outputs: "Výsledek odpovědnosti dané podčásti a stav zpracování.",
    settings: ["Aktivace podčásti", "Rozsah, limity a provozní politika", "Oprávnění, audit a monitoring"],
    checks: ["Kontrola kontraktu", "Kontrola bezpečnosti", "Integrační a regresní testy"],
    children
  };
});

const coreParts = [
  ["A1","AI ORCHESTRATOR TECHNOLOGY","Orchestrace požadavků, modelů, úkolů, agentů, kontextu a výstupů."],
  ["A2","CORE API","Hranice služeb, API a komunikačních kontraktů."],
  ["A3","MODULE CONNECT","Registrace, připojení a integrace modulů."],
  ["A4","CORE SECURITY","Bezpečnostní kontroly a hranice oprávnění."],
  ["A5","RESOURCE ENGINE","Přidělování a řízení využití zdrojů."],
  ["A6","CORE MONITOR","Provozní zdraví, telemetrie a monitoring."],
  ["A7","DEVELOPER INTERFACE","Vývojářská a integrační rozhraní."],
  ["A8","CORE GOVERNANCE","Politiky, schvalování, governance a dohled."],
  ["A9","CORE DATA ENGINE","Strukturovaná práce s daty a jejich životní cyklus."],
  ["A10","CORE EVENT ENGINE","Události, doručení, odběry a trasovatelnost."]
];

function Core1Explorer() {
  const [path, setPath] = useState<string[]>([]);
  const selected = useMemo(() => {
    if (!path.length) return null;
    let current: Node | undefined = path.length > 1 ? a1Nodes.find((node) => node.id === path[1]) : undefined;
    for (const id of path.slice(2)) current = current?.children.find((node) => node.id === id);
    return current ?? null;
  }, [path]);
  const rootId = path[0];
  const root = coreParts.find((part) => part[0] === rootId);
  const children = selected ? selected.children : rootId === "A1" ? a1Nodes : [];
  const depth = path.length + 1;

  return (
    <section className="panel core1-explorer" aria-labelledby="core1-heading">
      <div className="panel-heading">
        <div><p className="eyebrow">PROPULSIVE CORE 1</p><h2 id="core1-heading">Klikací technologická struktura</h2></div>
        <span className="tag">5 ÚROVNÍ</span>
      </div>
      <p className="muted">Vyber část. Každé kliknutí otevře další větev až do páté úrovně. Každá položka má vlastní technický detail.</p>
      <div className="core1-breadcrumb">
        <button className={!rootId ? "active" : ""} onClick={() => setPath([])}>CORE 1</button>
        {path.map((id, index) => <span key={id}><b>›</b><button onClick={() => setPath(path.slice(0,index+1))}>{id}</button></span>)}
      </div>
      {!rootId ? (
        <div className="core1-grid">
          {coreParts.map(([id,name,description]) => <button key={id} className="core1-choice" onClick={() => setPath([id])}><strong>{id}</strong><span>{name}</span><small>{description}</small><em>Otevřít nabídku →</em></button>)}
        </div>
      ) : rootId !== "A1" ? (
        <div className="core1-detail"><strong>{root?.[0]} · {root?.[1]}</strong><p>{root?.[2]}</p><p className="muted">Detailní podčásti této hlavní oblasti se doplní po obnovení přesných původních názvů. Názvy A2–A10 nejsou zde nahrazovány odhady.</p></div>
      ) : (
        <>
          <div className="core1-current"><span>AKTUÁLNÍ ÚROVEŇ {depth}</span><strong>{selected ? `${selected.id} · ${selected.name}` : "A1 · AI ORCHESTRATOR TECHNOLOGY"}</strong></div>
          <div className="core1-grid">
            {children.map((node) => <button key={node.id} className={path.includes(node.id) ? "core1-choice selected" : "core1-choice"} onClick={() => setPath([...path,node.id])}><strong>{node.id}</strong><span>{node.name}</span><small>{node.purpose}</small><em>{node.children.length ? "Otevřít další úroveň →" : "Zobrazit detail →"}</em></button>)}
          </div>
          {selected && <div className="core1-detail">
            <div className="core1-detail-head"><div><span>TECHNICKÁ SPECIFIKACE</span><h3>{selected.id} · {selected.name}</h3></div><button className="secondary" onClick={() => setPath(path.slice(0,-1))}>← Zpět</button></div>
            <p>{selected.purpose}</p>
            <div className="core1-detail-grid">
              <div><h4>Vstupy</h4><p>{selected.inputs}</p></div>
              <div><h4>Výstupy</h4><p>{selected.outputs}</p></div>
              <div><h4>Uživatelská / provozní nastavení</h4><ul>{selected.settings.map((item) => <li key={item}>{item}</li>)}</ul></div>
              <div><h4>Pravidla a testy</h4><ul>{selected.checks.map((item) => <li key={item}>{item}</li>)}</ul></div>
            </div>
            <p className="core1-note">Návaznosti: rodičovská funkce předává vstupní data; tato položka vrací verzovaný výsledek, stav a auditní metadata. Přístup je deny-by-default a citlivé údaje ani přístupové klíče se do nastavení neukládají.</p>
            {selected.children.length === 0 && <span className="status-good">Koncová položka – detail zobrazen.</span>}
          </div>}
        </>
      )}
      <div className="core1-footer"><span>{rootId ? `Vybraná cesta: ${path.join(" → ")}` : "Vyber jednu z deseti hlavních částí."}</span><button className="text-button" onClick={() => setPath([])}>Zpět na CORE 1</button></div>
    </section>
  );
}

export default Core1Explorer;
