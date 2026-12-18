import { useMemo, useState } from "react";
import "./consumer-ecosystem.css";

type Product = {
  id: string;
  name: string;
  category: "Osobní život" | "Finance" | "Vzdělávání" | "Práce" | "Domácnost" | "Bezpečnost";
  tagline: string;
  description: string;
  benefits: string[];
  status: "První vývojová etapa" | "Navazující etapa";
  icon: string;
};

const products: Product[] = [
  { id: "life", name: "WORLD AI LIFE", category: "Osobní život", tagline: "Osobní digitální pomocník", description: "Jedno místo pro plánování, úkoly, poznámky, osobní cíle a každodenní práci s AI.", benefits: ["Osobní plán a úkoly", "AI pomoc s běžnými činnostmi", "Přehled osobních projektů"], status: "První vývojová etapa", icon: "✳" },
  { id: "money", name: "WORLD MONEY", category: "Finance", tagline: "Přehled osobních financí", description: "Rozpočty, výdaje, cíle a přehled finančního života. Bez slibů výnosů a bez automatického nakládání s penězi.", benefits: ["Rozpočet a kategorizace výdajů", "Plán spoření", "Přehled finančních cílů"], status: "Navazující etapa", icon: "◈" },
  { id: "learn", name: "WORLD LEARN", category: "Vzdělávání", tagline: "Učení podle vlastního tempa", description: "Personalizované studijní plány, procvičování, vysvětlování a rozvoj dovedností.", benefits: ["Studijní plány", "Jazykové a odborné procvičování", "Sledování pokroku"], status: "První vývojová etapa", icon: "⌘" },
  { id: "business", name: "WORLD BUSINESS", category: "Práce", tagline: "Pracovní nástroje pro malé firmy", description: "Praktické pracovní prostředí pro živnostníky a malé podniky: zákazníci, nabídky, úkoly a provozní přehled.", benefits: ["Evidence zákazníků a zakázek", "Nabídky a pracovní úkoly", "Jednoduché provozní přehledy"], status: "Navazující etapa", icon: "▦" },
  { id: "travel", name: "WORLD TRAVEL", category: "Osobní život", tagline: "Cestování přehledně", description: "Plánování cest, itinerářů, rozpočtů a cestovních informací na jednom místě.", benefits: ["Itineráře a seznamy", "Cestovní rozpočet", "Sdílení plánů"], status: "Navazující etapa", icon: "⌁" },
  { id: "home", name: "WORLD HOME", category: "Domácnost", tagline: "Organizace domácnosti a rodiny", description: "Společný kalendář, seznamy, domácí úkoly a přehled rodinných plánů.", benefits: ["Rodinný kalendář", "Nákupní a domácí seznamy", "Rozdělení úkolů"], status: "Navazující etapa", icon: "⌂" },
  { id: "docs", name: "WORLD DOCS", category: "Práce", tagline: "Dokumenty bez zbytečné práce", description: "Bezpečná organizace dokumentů, shrnutí, překlady a pomoc s formuláři.", benefits: ["Shrnutí a třídění dokumentů", "Překlady a extrakce informací", "Šablony a formuláře"], status: "První vývojová etapa", icon: "▤" },
  { id: "protect", name: "WORLD PROTECT", category: "Bezpečnost", tagline: "Bezpečnější digitální život", description: "Pomoc s rozpoznáváním podezřelých zpráv, bezpečnostními návyky a kontrolou digitálního soukromí.", benefits: ["Kontrola podezřelých zpráv", "Bezpečnostní checklisty", "Přehled soukromí a oprávnění"], status: "Navazující etapa", icon: "⬡" },
  { id: "career", name: "WORLD CAREER", category: "Práce", tagline: "Další krok v kariéře", description: "Pomoc s životopisem, přípravou na pohovor, rozvojem dovedností a organizací hledání práce.", benefits: ["Tvorba a úprava životopisu", "Příprava na pohovor", "Plán rozvoje dovedností"], status: "Navazující etapa", icon: "↗" },
  { id: "automate", name: "WORLD AUTOMATE", category: "Práce", tagline: "Automatizace bez programování", description: "Propojování opakovaných úkolů a tvorba jednoduchých pracovních postupů s kontrolou uživatele.", benefits: ["Vizuální pracovní postupy", "Spouštěče a upozornění", "Schválení před citlivou akcí"], status: "Navazující etapa", icon: "⟳" }
];

const filters = ["Vše", "Osobní život", "Finance", "Vzdělávání", "Práce", "Domácnost", "Bezpečnost"] as const;

export default function ConsumerEcosystem() {
  const [filter, setFilter] = useState<(typeof filters)[number]>("Vše");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const visible = useMemo(() => products.filter((product) => {
    const matchesFilter = filter === "Vše" || product.category === filter;
    const search = query.trim().toLocaleLowerCase();
    const matchesSearch = !search || [product.name, product.tagline, product.description, product.category].join(" ").toLocaleLowerCase().includes(search);
    return matchesFilter && matchesSearch;
  }), [filter, query]);
  const active = products.find((product) => product.id === selected);

  return (
    <section className="consumer-ecosystem" id="consumer-products">
      <div className="consumer-heading">
        <div>
          <div className="section-index">WORLD CORE X / SPOTŘEBITELSKÝ EKOSYSTÉM</div>
          <h2>Deset produktů.<br/><em>Jedna společná platforma.</em></h2>
        </div>
        <p>Praktické digitální služby pro jednotlivce, rodiny, studenty, živnostníky a malé firmy. Jeden účet a společný bezpečnostní základ.</p>
      </div>
      <div className="consumer-toolbar">
        <label className="consumer-search">
          <span aria-hidden="true">⌕</span>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Hledat produkt nebo potřebu…" aria-label="Hledat produkty"/>
        </label>
        <div className="consumer-filters" aria-label="Filtrovat produkty">
          {filters.map((item) => <button key={item} type="button" className={filter === item ? "active" : ""} onClick={() => setFilter(item)}>{item}</button>)}
        </div>
      </div>
      <div className="consumer-grid">
        {visible.map((product, index) => (
          <article className={selected === product.id ? "consumer-card selected" : "consumer-card"} key={product.id}>
            <div className="consumer-card-top"><span className="consumer-icon" aria-hidden="true">{product.icon}</span><span className="consumer-number">{String(index + 1).padStart(2, "0")}</span></div>
            <span className="consumer-category">{product.category}</span>
            <h3>{product.name}</h3>
            <h4>{product.tagline}</h4>
            <p>{product.description}</p>
            <div className="consumer-card-bottom">
              <span className={product.status === "První vývojová etapa" ? "consumer-status priority" : "consumer-status"}>{product.status}</span>
              <button type="button" onClick={() => setSelected(selected === product.id ? null : product.id)} aria-expanded={selected === product.id}>Podrobnosti <span>↗</span></button>
            </div>
          </article>
        ))}
        {visible.length === 0 && <p className="consumer-empty">Žádný produkt neodpovídá hledání. Změňte filtr nebo hledaný výraz.</p>}
      </div>
      {active && (
        <div className="consumer-detail" aria-live="polite">
          <div><span className="consumer-category">DETAIL PRODUKTU</span><h3>{active.name}</h3><p>{active.description}</p></div>
          <ul>{active.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}</ul>
          <button type="button" onClick={() => setSelected(null)} aria-label="Zavřít detail">Zavřít ×</button>
        </div>
      )}
      <div className="consumer-principle"><span>JEDEN ÚČET</span><span>SDÍLENÁ BEZPEČNOST</span><span>JAZYKY A MĚNY PODLE REGIONU</span><span>BEZPLATNÝ ZÁKLAD</span></div>
    </section>
  );
}
