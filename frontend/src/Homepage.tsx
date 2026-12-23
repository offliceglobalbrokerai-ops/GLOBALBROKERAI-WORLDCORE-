import { useState } from "react";
import "./homepage.css";

type Offer = {
  id: string;
  title: string;
  category: string;
  status: "available" | "planned";
  model: string;
  audience: string;
  description: string;
  features: string[];
  detail: string;
};

const offers: Offer[] = [
  {
    id: "worldcore.free", title: "WORLD CORE X Free Core", category: "Platforma", status: "available",
    model: "Zdarma · trvale", audience: "Jednotlivci, podnikatelé, vývojáři",
    description: "Základní prostředí WORLD CORE X pro lokální práci, správu úloh a rozšiřování systému.",
    features: ["Lokální jádro a SQLite", "Základní AI úlohy s vlastním poskytovatelem", "Přehled modulů a pluginů", "Základní PICO analytika", "Lokální evidence a výměna CSV"],
    detail: "Free Core zůstává trvale zdarma. Nevyžaduje platební kartu, předplatné, vzdálené ověřování licence ani placenou AI službu. Dostupnost jednotlivých funkcí se řídí skutečně implementovaným rozsahem."
  },
  {
    id: "pico.intelligence", title: "PICO Intelligence", category: "Analytika", status: "planned",
    model: "Předplatné · cena bude zveřejněna před spuštěním", audience: "Jednotlivci, firmy, podniky",
    description: "Rozšířená analytika, přehledy, sledování ukazatelů a práce s daty.",
    features: ["Rozšířené přehledy a reporty", "Historie ukazatelů", "Monitorování datových zdrojů", "Vysvětlitelné souhrny"],
    detail: "Rozšířená komerční verze PICO je plánovaná. Současné základní analytické funkce zůstávají oddělené od budoucích placených funkcí."
  },
  {
    id: "workspace.business", title: "Business Workspace", category: "Pracovní prostředí", status: "planned",
    model: "Předplatné · cena bude zveřejněna před spuštěním", audience: "Malé a střední firmy, organizace",
    description: "Firemní pracovní prostor pro týmovou spolupráci, správu a řízení procesů.",
    features: ["Firemní pracovní prostor", "Role a oprávnění", "Týmové workflow", "Organizační přehled"],
    detail: "Firemní pracovní prostředí se rozšiřuje postupně. Aktuální evidence organizací není sama o sobě kompletní produkční firemní systém."
  },
  {
    id: "ai.orchestration", title: "AI Orchestration", category: "Umělá inteligence", status: "planned",
    model: "Podle využití · cena bude zveřejněna před spuštěním", audience: "Vývojáři, firmy, platformy",
    description: "Řízení AI úloh, výběr poskytovatele, limity nákladů a koordinace pracovních procesů.",
    features: ["Explicitní výběr poskytovatele", "Lokální AI integrace", "Řízení fronty úloh", "Budoucí měření využití"],
    detail: "Systém nepřepíná automaticky na placeného poskytovatele. Rozšířené řízené AI služby a účtování využití jsou plánované."
  },
  {
    id: "integration.api", title: "Global API & Integrations", category: "Integrace", status: "planned",
    model: "Podle využití · cena bude zveřejněna před spuštěním", audience: "Vývojáři, softwarové platformy, podniky",
    description: "Rozhraní a prověřené konektory pro propojení externích systémů.",
    features: ["Verzované API", "Konektory a webhooky", "Oprávnění pro integrace", "Evidence přístupů"],
    detail: "Rozsah konektorů, datové podmínky a ceny budou zveřejněny až po dokončení a bezpečnostním ověření jednotlivých integrací."
  },
  {
    id: "marketplace.plugins", title: "Plugin Marketplace", category: "Marketplace", status: "planned",
    model: "Transakční model · podmínky budou zveřejněny", audience: "Vývojáři, firmy, poskytovatelé",
    description: "Katalog rozšíření, nástrojů a služeb od prověřených poskytovatelů.",
    features: ["Katalog rozšíření", "Informace o vydavateli", "Oprávnění a kompatibilita", "Budoucí licence a transakce"],
    detail: "Marketplace je plánovaný. Zobrazení nabídky neznamená, že je plugin ověřený, dostupný ke stažení nebo schválený k prodeji."
  },
  {
    id: "intelligence.global-trade", title: "Global Trade Intelligence", category: "Tržní inteligence", status: "planned",
    model: "Předplatné · cena bude zveřejněna před spuštěním", audience: "Výrobci, obchodníci, logistika",
    description: "Informace o trzích, dodavatelích a obchodních příležitostech podle ověřených zdrojů.",
    features: ["Tržní přehledy", "Dodavatelské informace", "Obchodní příležitosti", "Původ a oprávnění dat"],
    detail: "Služba bude zpřístupňována podle dostupnosti zdrojů, jejich licencí a právního posouzení jednotlivých jurisdikcí."
  },
  {
    id: "enterprise.governance", title: "Enterprise Governance", category: "Enterprise", status: "planned",
    model: "Individuální smlouva · cena po specifikaci", audience: "Velké společnosti a instituce",
    description: "Rozšířené řízení, audit, provozní pravidla a organizační kontrola.",
    features: ["Centrální správa", "Auditní přehledy", "Řízení přístupů", "Individuální provozní podmínky"],
    detail: "Enterprise nabídka bude připravena až po dokončení příslušných bezpečnostních, provozních a smluvních kontrol."
  }
];

const futureAreas = [
  ["AI Personal X", "Osobní asistent, kalendář, úkoly, hlasové ovládání a práce se soubory."],
  ["AI Workforce", "Koordinace specializovaných AI pracovních rolí a schvalovaných úkolů."],
  ["Education & Work", "Vzdělávání propojené s praktickou tvorbou, projekty a prací."],
  ["Developer Hub", "Vývojářské prostředí, dokumentace, API a správa projektů."],
  ["Opportunities", "Přehled pracovních, obchodních a tvůrčích příležitostí."]
];

export default function Homepage({ onOpenWorkspace }: { onOpenWorkspace: () => void }) {
  const [selected, setSelected] = useState<Offer | null>(null);
  const [filter, setFilter] = useState("Vše");
  const visibleOffers = offers.filter((offer) => filter === "Vše" || offer.category === filter);

  return (
    <main className="home-shell">
      <header className="home-nav">
        <a className="home-brand" href="#top" aria-label="GLOBALBROKERAI hlavní stránka">
          <span className="home-brand-mark">G</span>
          <span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span>
        </a>
        <nav aria-label="Hlavní navigace">
          <a href="#platforma">Platforma</a><a href="#nabidky">Služby</a><a href="#principy">Jak funguje</a>
        </nav>
        <button className="home-nav-cta" onClick={onOpenWorkspace}>Otevřít prostředí <span>↗</span></button>
      </header>

      <section className="home-hero" id="top">
        <div className="home-hero-copy">
          <span className="home-overline"><i /> GLOBÁLNÍ DIGITÁLNÍ EKOSYSTÉM</span>
          <h1>Jedno prostředí.<br /><em>Nové možnosti</em> pro každého.</h1>
          <p>WORLD CORE X propojuje inteligenci, práci, podnikání, data a digitální služby do modulární platformy pro jednotlivce, firmy i organizace.</p>
          <div className="home-hero-actions">
            <a className="home-primary" href="#nabidky">Prozkoumat služby <span>→</span></a>
            <button className="home-secondary" onClick={onOpenWorkspace}>Otevřít pracovní prostředí</button>
          </div>
          <div className="home-trust-line"><span>LOKÁLNÍ JÁDRO</span><b>·</b><span>MODULÁRNÍ SYSTÉM</span><b>·</b><span>BEZ POVINNÉ PLACENÉ AI</span></div>
        </div>
        <div className="home-orbit" aria-hidden="true">
          <div className="orbit-ring ring-one" /><div className="orbit-ring ring-two" /><div className="orbit-ring ring-three" />
          <div className="orbit-globe"><span>WORLD<br />CORE <b>X</b></span></div>
          <div className="orbit-node node-top">AI INTELLIGENCE</div><div className="orbit-node node-right">BUSINESS</div><div className="orbit-node node-bottom">GLOBAL DATA</div><div className="orbit-node node-left">ECOSYSTEM</div>
        </div>
      </section>

      <section className="home-proof" id="platforma">
        <div><strong>1 platforma</strong><span>pro osobní i pracovní využití</span></div>
        <div><strong>Modulární systém</strong><span>služby se rozvíjejí samostatně</span></div>
        <div><strong>Free Core</strong><span>trvale bez poplatku</span></div>
        <div><strong>Globální směr</strong><span>lokalizace podle trhů a jurisdikcí</span></div>
      </section>

      <section className="home-section" id="nabidky">
        <div className="home-section-heading">
          <div><span className="home-kicker">KATALOG SLUŽEB</span><h2>Vyberte, co potřebujete.</h2><p>Každá služba má vlastní rozsah, popis a obchodní model. Dostupnost uvádíme podle skutečného stavu vývoje.</p></div>
          <span className="home-catalog-note">Nabídky a jejich stav</span>
        </div>
        <div className="home-filters" role="group" aria-label="Filtrovat nabídky">
          {["Vše", "Platforma", "Analytika", "Pracovní prostředí", "Umělá inteligence", "Integrace", "Marketplace", "Tržní inteligence", "Enterprise"].map((item) =>
            <button key={item} className={filter === item ? "active" : ""} onClick={() => setFilter(item)}>{item}</button>
          )}
        </div>
        <div className="home-offer-grid">
          {visibleOffers.map((offer, index) => (
            <button className="home-offer-card" key={offer.id} onClick={() => setSelected(offer)}>
              <div className="offer-card-top"><span className="offer-icon">{["◈", "⌁", "▦", "✳", "⌘", "◇", "◎", "⬡"][offers.indexOf(offer)]}</span><span className={offer.status === "available" ? "offer-status live" : "offer-status"}>{offer.status === "available" ? "DOSTUPNÉ" : "PŘIPRAVUJE SE"}</span></div>
              <span className="offer-category">{offer.category}</span><h3>{offer.title}</h3><p>{offer.description}</p>
              <div className="offer-card-bottom"><strong>{offer.model}</strong><span>Detail nabídky ↗</span></div>
            </button>
          ))}
        </div>
      </section>

      <section className="home-future">
        <div><span className="home-kicker">DALŠÍ OBLASTI VÝVOJE</span><h2>Ekosystém se rozšiřuje.</h2><p>Jednotlivé části se budou připojovat postupně, po implementaci, testování a ověření jejich připravenosti.</p></div>
        <div className="future-list">{futureAreas.map(([name, description]) => <article key={name}><span>＋</span><div><h3>{name}</h3><p>{description}</p></div><small>PLÁNOVÁNO</small></article>)}</div>
      </section>

      <section className="home-principles" id="principy">
        <span className="home-kicker">ZÁKLADNÍ PRINCIPY</span><h2>Platforma, která jasně odděluje možnosti od slibů.</h2>
        <div className="principle-grid">
          <article><b>01</b><h3>Free Core zůstává zdarma</h3><p>Základní jádro není podmíněno předplatným ani vzdáleným ověřením licence.</p></article>
          <article><b>02</b><h3>Žádné skryté placené přepnutí</h3><p>AI poskytovatel se vybírá výslovně. Systém bez souhlasu nepřechází na placenou službu.</p></article>
          <article><b>03</b><h3>Ověřená dostupnost</h3><p>Plánované moduly nejsou vydávány za hotové produkty a nelze je předčasně zakoupit.</p></article>
        </div>
      </section>

      <footer className="home-footer"><div className="home-brand"><span className="home-brand-mark">G</span><span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span></div><span>Modulární globální platforma · Vývoj a dostupnost služeb se průběžně ověřují.</span><a href="#top">Zpět nahoru ↑</a></footer>

      {selected && <div className="offer-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null); }}>
        <section className="offer-modal" role="dialog" aria-modal="true" aria-labelledby="offer-modal-title">
          <button className="offer-modal-close" onClick={() => setSelected(null)} aria-label="Zavřít">×</button>
          <span className={selected.status === "available" ? "offer-status live" : "offer-status"}>{selected.status === "available" ? "DOSTUPNÉ" : "PŘIPRAVUJE SE"}</span>
          <span className="offer-category">{selected.category}</span><h2 id="offer-modal-title">{selected.title}</h2><p className="offer-modal-intro">{selected.description}</p>
          <div className="offer-modal-price">{selected.model}</div>
          <h3>Co služba zahrnuje</h3><ul>{selected.features.map((feature) => <li key={feature}>{feature}</li>)}</ul>
          <div className="offer-modal-detail">{selected.detail}</div>
          {selected.status === "available" ? <button className="home-primary modal-cta" onClick={() => { setSelected(null); onOpenWorkspace(); }}>Otevřít pracovní prostředí →</button> : <p className="offer-modal-footnote">Tato nabídka zatím není určena k objednání ani platbě.</p>}
        </section>
      </div>}
    </main>
  );
}
