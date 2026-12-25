import { useEffect, useMemo, useState } from "react";
import AccountPanel from "./AccountPanel";
import { api, type AccountUser } from "./api";

type ModuleInfo = {
  id: string;
  number: string;
  title: string;
  category: string;
  summary: string;
  detail: string;
  features: string[];
};

const modules: ModuleInfo[] = [
  { id: "omega", number: "01", title: "OMEGA – Central Brain", category: "Řízení platformy", summary: "Centrální mozek a koordinace celého ekosystému.", detail: "OMEGA propojuje systémové moduly, řídí jejich spolupráci a poskytuje jednotné kontrolní centrum. Samotné moduly si zachovávají jasně vymezené odpovědnosti.", features: ["Centrální koordinace", "Řízení modulů a procesů", "Stav systému a dohled", "Bezpečné předávání úloh"] },
  { id: "intelligence", number: "02", title: "AI Intelligence", category: "Umělá inteligence", summary: "Osobní a pracovní AI asistenti pro každodenní úkoly.", detail: "Sada inteligentních nástrojů pro práci s informacemi, dokumenty a úkoly. Připojení externích poskytovatelů je volitelné a jejich použití musí být výslovně nastaveno.", features: ["AI Personal X", "Hlasové ovládání", "Práce s dokumenty", "Analýzy a automatizace"] },
  { id: "business", number: "03", title: "Business OS", category: "Podnikání a firmy", summary: "Pracovní prostředí pro podnikatele, týmy a společnosti.", detail: "Jednotné prostředí pro organizaci firemní práce, projektů, zákaznických procesů a interních informací.", features: ["Firemní pracovní prostor", "Projekty a úkoly", "Procesy a dokumentace", "Týmová spolupráce"] },
  { id: "markets", number: "04", title: "Market Intelligence", category: "Trhy a data", summary: "Přehled trhu, dat a obchodních příležitostí.", detail: "Nástroje pro práci s daty a informacemi o trzích. Výstupy mají uvádět zdroje, časové období a omezení použitých dat.", features: ["Analýza trhu", "Datové přehledy", "Srovnání příležitostí", "Evidence zdrojů"] },
  { id: "education", number: "05", title: "Education & Work", category: "Vzdělávání a práce", summary: "Vzdělávání propojené s praktickými projekty.", detail: "Prostor pro rozvoj dovedností, studium a praktickou práci na projektech, které lze využít v podnikání i zaměstnání.", features: ["Studijní prostředí", "Praktické projekty", "Rozvoj dovedností", "Pracovní příležitosti"] },
  { id: "marketplace", number: "06", title: "Global Marketplace", category: "Tržiště", summary: "Digitální produkty, služby, licence a poskytovatelé.", detail: "Tržiště, ve kterém mohou zákazníci vyhledávat nabídky a poskytovatelé prezentovat své produkty a služby.", features: ["Katalog služeb", "Digitální produkty", "Licence a nabídky", "Profily poskytovatelů"] },
  { id: "economy", number: "07", title: "Payments & Economy", category: "Platby a ekonomika", summary: "Předplatné, fakturace a platební procesy.", detail: "Ekonomická vrstva pro správu tarifů, předplatného a plateb. Platební funkce se aktivují až po samostatném bezpečném napojení poskytovatele.", features: ["Tarify a předplatné", "Fakturace", "Přehled transakcí", "Lokální měny"] },
  { id: "cloud", number: "08", title: "Cloud & Technology", category: "Technologie", summary: "Technologické prostředí, úložiště a vývoj.", detail: "Rozšiřitelná technologická vrstva pro správu souborů, vývojářské nástroje, API a případné cloudové služby.", features: ["Úložiště a soubory", "Vývojářské nástroje", "API a integrace", "Hosting a servery"] },
  { id: "security", number: "09", title: "Security & Governance", category: "Bezpečnost", summary: "Identita, oprávnění, ochrana a audit.", detail: "Bezpečnostní a správní pravidla pro přístup k systému, ochranu dat, auditovatelnost a řízení oprávnění.", features: ["Účty a identita", "Přístupová oprávnění", "Auditní záznamy", "Bezpečnostní dohled"] },
  { id: "evidence", number: "10", title: "OMEGA Evidence & Control", category: "Kontrola podfunkcí", summary: "Evidence, verzování a řízení systémových podfunkcí.", detail: "Centrální evidence podfunkcí, jejich verzí, stavů, závislostí, oprávnění, výsledků a provozních kontrol.", features: ["Registr podfunkcí", "Verzování a závislosti", "Monitoring stavů", "Audit výsledků"] }
];

const audiences = [
  { id: "individual", label: "Jednotlivci", text: "Osobní účet, AI asistent, dokumenty a každodenní organizace." },
  { id: "business", label: "Podnikatelé a firmy", text: "Firemní pracovní prostor, projekty, automatizace a obchodní nástroje." },
  { id: "family", label: "Rodiny", text: "Sdílená organizace, vzdělávání a přehled osobních služeb." },
  { id: "student", label: "Studenti", text: "Studium, praktické projekty, dovednosti a příprava na práci." }
];

export default function LandingPage({ onOpenDashboard }: { onOpenDashboard: () => void }) {
  const [selected, setSelected] = useState("omega");
  const [audience, setAudience] = useState("individual");
  const [query, setQuery] = useState("");
  const [account, setAccount] = useState<AccountUser | null>(null);
  const [accountOpen, setAccountOpen] = useState(false);
  useEffect(() => {
    let active = true;
    void api.currentAccount().then((user) => {
      if (active) setAccount(user);
    }).catch(() => {
      if (active) setAccount(null);
    });
    return () => { active = false; };
  }, []);
  const active = modules.find((item) => item.id === selected) ?? modules[0];
  const activeAudience = audiences.find((item) => item.id === audience) ?? audiences[0];
  const filtered = useMemo(() => modules.filter((item) => `${item.title} ${item.category} ${item.summary}`.toLowerCase().includes(query.toLowerCase())), [query]);

  return (
    <main className="landing">
      <header className="landing-header">
        <a className="landing-brand" href="#home" aria-label="GLOBALBROKERAI – úvod">
          <span className="landing-brand-mark">G</span>
          <span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span>
        </a>
        <nav className="landing-nav" aria-label="Hlavní navigace">
          <a href="#platform">Platforma</a><a href="#audience">Pro koho</a><a href="#services">Služby</a>
        </nav>
        <div className="landing-header-actions">
          <span className="landing-language">CZ · EUR</span>
          <button className="landing-login" onClick={() => setAccountOpen(true)}>{account ? account.display_name : "Můj účet"} <span aria-hidden="true">↗</span></button>
          <button className="landing-login" onClick={onOpenDashboard}>Pracovní prostor <span aria-hidden="true">↗</span></button>
        </div>
      </header>

      <section className="landing-hero" id="home">
        <div className="landing-hero-copy">
          <p className="landing-eyebrow"><span /> GLOBÁLNÍ DIGITÁLNÍ EKOSYSTÉM</p>
          <h1>Jeden svět.<br /><em>Jedna platforma.</em><br />Nové možnosti.</h1>
          <p className="landing-lead">Digitální prostředí, které propojuje umělou inteligenci, podnikání, vzdělávání, technologie a služby na jednom místě.</p>
          <div className="landing-hero-actions">
            <button className="landing-primary" onClick={onOpenDashboard}>Otevřít pracovní prostor <span aria-hidden="true">→</span></button>
            <a className="landing-secondary" href="#platform">Prozkoumat platformu</a>
          </div>
          <div className="landing-proof"><span>01 / JEDNOTNÉ PROSTŘEDÍ</span><span>02 / MODULÁRNÍ SYSTÉM</span><span>03 / LOKÁLNÍ KONTROLA</span></div>
        </div>
        <div className="landing-orbit" aria-label="Modulární platforma GLOBALBROKERAI">
          <div className="orbit-ring orbit-ring-one" /><div className="orbit-ring orbit-ring-two" />
          <div className="orbit-center"><span>WORLD</span><strong>CORE X</strong><small>GLOBALBROKERAI</small></div>
          <span className="orbit-node node-top">AI</span><span className="orbit-node node-right">OS</span><span className="orbit-node node-bottom">DATA</span><span className="orbit-node node-left">∞</span>
        </div>
      </section>

      <section className="landing-facts" aria-label="Rozsah platformy">
        <div><strong>195</strong><span>cílových trhů</span></div><div><strong>01</strong><span>globální ekosystém</span></div><div><strong>10</strong><span>oblastí v tomto katalogu</span></div><div><strong>∞</strong><span>možnosti rozšiřování</span></div>
      </section>

      <section className="landing-section" id="audience">
        <div className="landing-section-heading"><div><p className="landing-eyebrow">JEDNA PLATFORMA PRO RŮZNÉ POTŘEBY</p><h2>Váš prostor.<br /><em>Vaše možnosti.</em></h2></div><p>Vstupní prostředí se přizpůsobí typu zákazníka, jeho zemi, jazyku a dostupným službám.</p></div>
        <div className="audience-tabs" role="tablist" aria-label="Typ zákazníka">
          {audiences.map((item) => <button key={item.id} role="tab" aria-selected={audience === item.id} className={audience === item.id ? "audience-tab active" : "audience-tab"} onClick={() => setAudience(item.id)}>{item.label}<span>↗</span></button>)}
        </div>
        <div className="audience-detail"><span className="audience-index">VSTUP / {String(audiences.findIndex((item) => item.id === audience) + 1).padStart(2, "0")}</span><div><h3>{activeAudience.label}</h3><p>{activeAudience.text}</p></div><button onClick={onOpenDashboard}>Otevřít prostor →</button></div>
      </section>

      <section className="landing-section modules-section" id="platform">
        <div className="landing-section-heading"><div><p className="landing-eyebrow">WORLD CORE X / ARCHITEKTURA</p><h2>Vše důležité.<br /><em>Propojeno v celku.</em></h2></div><p>Vyberte oblast a zobrazte její zaměření a hlavní schopnosti. Jednotlivé části se rozvíjejí samostatně a spolupracují přes definovaná rozhraní.</p></div>
        <div className="module-browser" id="services">
          <div className="module-list">
            <label className="module-search"><span aria-hidden="true">⌕</span><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Hledat oblast platformy…" aria-label="Hledat oblast platformy" /></label>
            {filtered.map((item) => <button key={item.id} className={selected === item.id ? "module-option active" : "module-option"} onClick={() => setSelected(item.id)}><span className="module-number">{item.number}</span><span className="module-option-copy"><strong>{item.title}</strong><small>{item.category}</small></span><span className="module-arrow">↗</span></button>)}
            {filtered.length === 0 && <p className="module-empty">Žádná oblast neodpovídá hledání.</p>}
          </div>
          <article className="module-detail">
            <div className="module-detail-top"><span>MODUL / {active.number}</span><span>{active.category}</span></div>
            <h3>{active.title}</h3><p className="module-summary">{active.summary}</p><p className="module-description">{active.detail}</p>
            <div className="module-feature-heading">HLAVNÍ SCHOPNOSTI</div>
            <ul>{active.features.map((feature) => <li key={feature}><span>+</span>{feature}</li>)}</ul>
            <button className="module-detail-action" onClick={onOpenDashboard}>Otevřít pracovní prostředí <span>→</span></button>
          </article>
        </div>
      </section>

      <section className="landing-cta">
        <div><p className="landing-eyebrow">GLOBALBROKERAI – WORLD CORE X</p><h2>Začněte na jednom místě.</h2><p>Jeden účet. Přehledné služby. Prostor pro osobní i profesionální růst.</p></div>
        <button className="landing-primary" onClick={onOpenDashboard}>Vstoupit do platformy <span>→</span></button>
      </section>

      <footer className="landing-footer"><a className="landing-brand" href="#home"><span className="landing-brand-mark">G</span><span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span></a><span>Globální digitální platforma · Modularita · Kontrola · Rozšiřitelnost</span><a href="#home">NAHORU ↑</a></footer>
      {accountOpen && <AccountPanel account={account} onAccountChange={setAccount} onClose={() => setAccountOpen(false)} />}
    </main>
  );
}
