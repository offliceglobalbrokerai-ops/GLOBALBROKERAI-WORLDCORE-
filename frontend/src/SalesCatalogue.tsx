import { useEffect, useState } from "react";
import { api } from "./api";

const products = [
  { n: "01", name: "Personal Workspace", offeringId: "workspace.personal", desc: "Pokročilé osobní pracovní prostředí pro úkoly, přehledy a digitální pracovní postupy.", buyers: "Jednotlivci, profesionálové", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "02", name: "PICO Intelligence", offeringId: "pico.intelligence", desc: "Rozšířená analytika, souhrny, signály a přehledy nad dostupnými daty.", buyers: "Jednotlivci, firmy, analytici", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "03", name: "AI Orchestration", offeringId: "ai.orchestration", desc: "Řízení AI úloh, modelů, poskytovatelů a automatizovaných pracovních postupů.", buyers: "Vývojáři, firmy, digitální platformy", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "04", name: "Business Workspace", offeringId: "workspace.business", desc: "Firemní pracovní prostředí, organizace, týmy, role a řízení přístupů.", buyers: "Malé a střední firmy, korporace", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "05", name: "Global API & Integrations", offeringId: "integration.api", desc: "Verzovaná API, konektory, webhooky a napojení externích aplikací a systémů.", buyers: "Vývojáři, IT společnosti, platformy", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "06", name: "Plugin Marketplace", offeringId: "marketplace.plugins", desc: "Vyhledávání a distribuce rozšíření s kontrolou vydavatelů, podpisů a integrity balíčků.", buyers: "Vývojáři, firmy, poskytovatelé pluginů", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "07", name: "Global Trade Intelligence", offeringId: "intelligence.global-trade", desc: "Obchodní, dodavatelské a tržní přehledy pro podporu mezinárodního rozhodování.", buyers: "Výrobci, exportéři, obchodníci, logistika", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "08", name: "Enterprise Governance", offeringId: "enterprise.governance", desc: "Podniková správa identit, oprávnění, auditů, zásad a odpovědností.", buyers: "Velké společnosti, instituce", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "09", name: "Jurisdiction & Compliance Packs", offeringId: "jurisdiction.compliance", desc: "Regionální konfigurace pravidel, lokalizace, ochrany dat a regulatorních požadavků.", buyers: "Firmy, instituce, globální platformy", status: "PLÁNOVÁNO · NENÍ V PRODEJI" },
  { n: "10", name: "White-label & Platform Partnerships", offeringId: "platform.white-label", desc: "Partnerské nasazení, integrace a schválené možnosti přizpůsobení platformy značce partnera.", buyers: "Technologické firmy, platformy, strategičtí partneři", status: "PLÁNOVÁNO · NENÍ V PRODEJI" }
];

const customers = [
  ["Jednotlivec", "Bezplatný Free Core a podle potřeby budoucí rozšíření Personal Workspace"],
  ["Profesionál", "Osobní pracovní prostředí a analytické nástroje"],
  ["Malá a střední firma", "Firemní pracovní prostředí, AI nástroje a integrace"],
  ["Velká společnost", "Podniková správa, audit a řízení přístupů"],
  ["Výrobce a exportér", "Budoucí obchodní a dodavatelské přehledy"],
  ["Obchodník a distributor", "Nástroje pro obchodní data a mezinárodní spolupráci"],
  ["Logistická společnost", "Budoucí přehledy dodavatelských řetězců"],
  ["Vývojář a IT firma", "API, integrace a distribuce pluginů"],
  ["Instituce a veřejný sektor", "Regionální pravidla, správa a audit podle schválené dostupnosti"],
  ["Digitální platforma a partner", "Partnerské integrace a white-label řešení"]
];

export default function SalesCatalogue() {
  const [availability, setAvailability] = useState<Record<string, string>>({});
  const [catalogueStatus, setCatalogueStatus] = useState("OVĚŘUJI KATALOG");
  useEffect(() => {
    let active = true;
    api.commerceOfferings().then((result) => {
      if (!active) return;
      const next: Record<string, string> = {};
      for (const offering of result.offerings) next[offering.offering_id] = offering.availability;
      setAvailability(next);
      setCatalogueStatus(result.checkout_enabled ? "CHECKOUT AKTIVNÍ" : "KATALOG AKTUALIZOVÁN · NÁKUP VYPNUT");
    }).catch(() => {
      if (active) setCatalogueStatus("STAV KATALOGU NELZE OVĚŘIT");
    });
    return () => { active = false; };
  }, []);
  return (
    <section className="sales-catalogue" aria-labelledby="sales-products-title">
      <div className="section-index">PRODUKTOVÝ KATALOG / WORLD CORE X · {catalogueStatus}</div>
      <div className="section-heading">
        <div><h2 id="sales-products-title">Jeden globální ekosystém.<br/><em>Deset produktových oblastí.</em></h2></div>
        <p>Každá oblast má definovaného zákazníka a zamýšlený rozsah. Plánované produkty zatím nejsou dostupné k nákupu.</p>
      </div>
      <div className="product-feature">
        <div>
          <div className="product-label">ZÁKLAD PLATFORMY</div>
          <h3>WORLD CORE X<br/><em>Free Core</em></h3>
          <p>Trvale bezplatný základ platformy. Bez povinného předplatného, expirace nebo povinného vzdáleného ověřování licence.</p>
          <ul><li>Základní lokální pracovní prostředí</li><li>Jádro a základní AI pracovní postupy</li><li>Základní PICO a analytické funkce</li><li>Rozšiřitelná modulární architektura</li></ul>
          <div className="free-price">ZDARMA <span>· TRVALE BEZPLATNÝ ZÁKLAD</span></div>
        </div>
        <div className="product-side"><div className="product-side-top">WORLD CORE X / ACCESS</div><div className="access-ring"><span>FREE</span><strong>CORE</strong><small>ALWAYS FREE</small></div><div className="product-side-bottom"><span>NO EXPIRY</span><span>NO REQUIRED BILLING</span></div></div>
      </div>
      <div className="sales-product-grid">
        {products.map((product) => (
          <article className="sales-product-card" key={product.n}>
            <div className="sales-card-top"><span>{product.n} / WORLD CORE X</span><small>{availability[product.offeringId] === "available" ? "DOSTUPNÉ" : availability[product.offeringId] ? "PLÁNOVÁNO · NENÍ V PRODEJI" : product.status}</small></div>
            <div className="sales-product-symbol" aria-hidden="true">{product.n}</div>
            <h3>{product.name}</h3>
            <p>{product.desc}</p>
            <div className="sales-buyers"><span>PRO KOHO</span><strong>{product.buyers}</strong></div>
          </article>
        ))}
      </div>
      <div className="sales-customer-block">
        <div className="section-index">ZÁKAZNICKÉ SEGMENTY</div>
        <h2 id="sales-customer-title">Komu bude platforma sloužit</h2>
        <div className="sales-table-wrap">
          <table className="sales-customer-table">
            <thead><tr><th>Zákazník</th><th>Plánovaná hodnota</th></tr></thead>
            <tbody>{customers.map(([customer, offer]) => <tr key={customer}><td>{customer}</td><td>{offer}</td></tr>)}</tbody>
          </table>
        </div>
      </div>
      <p className="sales-disclaimer">Ceny, tarify, regionální dostupnost a objednávky budou zveřejněny až po dokončení a ověření obchodního a platebního systému. Zobrazení produktu v katalogu neznamená, že je již technicky dokončen nebo připraven k prodeji. Free Core zůstává bezplatným základem.</p>
    </section>
  );
}
