const products = [
  { n: "01", name: "WORLD CORE X", desc: "Centrální platforma pro správu dat, procesů, uživatelů, organizací a digitálních služeb.", buyers: "Jednotlivci, malé i velké firmy, instituce", status: "ZÁKLAD PLATFORMY" },
  { n: "02", name: "PICO Intelligence", desc: "Vyhledávání a propojování dodavatelů, odběratelů, produktů a obchodních vztahů.", buyers: "Výrobci, obchodníci, nákupčí", status: "INTELIGENCE" },
  { n: "03", name: "Business Intelligence", desc: "Analýzy firem, trhů, konkurence, trendů a dostupných obchodních dat.", buyers: "Vedení firem, analytici, investoři", status: "ANALYTIKA" },
  { n: "04", name: "AI Agent System", desc: "Specializovaní agenti pro výzkum, analýzu, správu úkolů a řízenou automatizaci.", buyers: "Firmy, týmy, profesionálové", status: "AI SYSTÉM" },
  { n: "05", name: "Plugin Marketplace", desc: "Katalog rozšíření, konektorů, podnikových nástrojů a specializovaných modulů.", buyers: "Firmy, vývojáři, poskytovatelé pluginů", status: "TRŽIŠTĚ" },
  { n: "06", name: "Global Trade Intelligence", desc: "Obchodní příležitosti, logistika, dodavatelské řetězce a tržní přehledy.", buyers: "Výrobci, exportéři, logistika, obchodníci", status: "GLOBÁLNÍ OBCHOD" },
  { n: "07", name: "Security & Compliance", desc: "Správa identit, oprávnění, auditů, jurisdikcí a bezpečnostních kontrol.", buyers: "Velké společnosti, instituce, IT správci", status: "BEZPEČNOST" },
  { n: "08", name: "Global API Platform", desc: "Přístup k funkcím WORLD CORE X přes API pro aplikace a podnikové systémy.", buyers: "IT společnosti, vývojáři, platformy", status: "INTEGRACE" }
];

const customers = [
  ["Malá firma", "Správu firmy a AI asistenty"],
  ["Velká společnost", "Podnikovou platformu a řízení týmů"],
  ["Výrobce", "Dodavatele, odběratele a nové trhy"],
  ["Obchodník", "Obchodní příležitosti a kontakty"],
  ["Investor", "Analytické nástroje a tržní přehledy"],
  ["Logistická firma", "Řízení dodavatelských řetězců"],
  ["IT společnost", "API, integrace a pluginy"],
  ["Instituce a platformy", "Bezpečnost, správu a regionální moduly"]
];

export default function SalesCatalogue() {
  return (
    <section className="sales-catalogue" aria-labelledby="sales-products-title">
      <div className="section-index">04 — CO KONKRÉTNĚ NABÍZÍME</div>
      <div className="section-heading">
        <div><h2 id="sales-products-title">Osm hlavních produktů.<br/><em>Jeden propojený ekosystém.</em></h2></div>
        <p>Každý produkt má jasně definovaného zákazníka a rozsah. Nabídka neznamená, že jsou všechny moduly již provozně dokončené.</p>
      </div>
      <div className="sales-product-grid">
        {products.map((product) => (
          <article className="sales-product-card" key={product.n}>
            <div className="sales-card-top"><span>{product.n} / WORLD CORE X</span><small>{product.status}</small></div>
            <div className="sales-product-symbol" aria-hidden="true">{product.n}</div>
            <h3>{product.name}</h3>
            <p>{product.desc}</p>
            <div className="sales-buyers"><span>PRO KOHO</span><strong>{product.buyers}</strong></div>
          </article>
        ))}
      </div>
      <div className="sales-customer-block">
        <div className="section-index">05 — ZÁKAZNÍCI A HODNOTA</div>
        <h2 id="sales-customer-title">Co konkrétně zákazníci kupují</h2>
        <div className="sales-table-wrap">
          <table className="sales-customer-table">
            <thead><tr><th>Zákazník</th><th>Co mu platforma nabídne</th></tr></thead>
            <tbody>{customers.map(([customer, offer]) => <tr key={customer}><td>{customer}</td><td>{offer}</td></tr>)}</tbody>
          </table>
        </div>
      </div>
      <p className="sales-disclaimer">Ceny, placené tarify, regionální dostupnost a objednávky budou zveřejněny až po dokončení příslušného obchodního a platebního systému. Free Core zůstává bezplatným základem.</p>
    </section>
  );
}
