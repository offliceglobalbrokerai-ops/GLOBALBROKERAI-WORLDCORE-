import { useEffect, useMemo, useState } from "react";

type CustomerType = "personal" | "business" | "enterprise" | "education" | "developer" | "freelancer";
type Locale = "cs" | "en" | "de" | "es" | "fr";
const countryCodes = "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW".split(" ");
const currencyByCountry: Record<string, string> = {
  CZ:"CZK", SK:"EUR", DE:"EUR", AT:"EUR", FR:"EUR", ES:"EUR", IT:"EUR", NL:"EUR", BE:"EUR", FI:"EUR", IE:"EUR", PT:"EUR", GR:"EUR", SI:"EUR", EE:"EUR", LV:"EUR", LT:"EUR", LU:"EUR", CY:"EUR", MT:"EUR", HR:"EUR",
  GB:"GBP", US:"USD", CA:"CAD", AU:"AUD", NZ:"NZD", CH:"CHF", PL:"PLN", HU:"HUF", RO:"RON", BG:"BGN", DK:"DKK", SE:"SEK", NO:"NOK", IS:"ISK",
  JP:"JPY", CN:"CNY", IN:"INR", KR:"KRW", SG:"SGD", HK:"HKD", TW:"TWD", TH:"THB", MY:"MYR", ID:"IDR", PH:"PHP", VN:"VND",
  BR:"BRL", MX:"MXN", AR:"ARS", CL:"CLP", CO:"COP", ZA:"ZAR", NG:"NGN", KE:"KES", EG:"EGP", TR:"TRY", IL:"ILS", SA:"SAR", AE:"AED"
};
const translations: Record<Locale, Record<string, string>> = {
  cs: { eyebrow:"GLOBÁLNÍ VSTUPNÍ PROSTŘEDÍ", title:"Nastavte si svůj", accent:"svět platformy.", intro:"Vyberte zemi, jazyk, měnu a typ zákazníka. Nabídka se přizpůsobí vašemu pracovnímu prostředí.", country:"Země / trh", language:"Jazyk", currency:"Měna", customer:"Typ zákazníka", continue:"Pokračovat do platformy", free:"Free Core je bezplatný základ", available:"Dostupný základ", planned:"Plánováno – zatím není aktivní", products:"Doporučené oblasti", note:"Výběr země a měny je pouze uživatelské nastavení. Dostupnost, daně a platby musí být potvrzeny podle skutečných místních podmínek.", personal:"Jednotlivec", business:"Firma", enterprise:"Enterprise", education:"Vzdělávání", developer:"Vývojář", freelancer:"Freelancer", core:"WORLD CORE X", workspace:"Osobní pracovní prostředí", ai:"AI Workforce", market:"Market Intelligence", commerce:"Marketplace a digitální služby", region:"Vybraný trh", all:"Zobrazit katalog produktů" },
  en: { eyebrow:"GLOBAL ENTRY EXPERIENCE", title:"Set up your", accent:"world workspace.", intro:"Choose your country, language, currency and customer type. The experience adapts to your workspace.", country:"Country / market", language:"Language", currency:"Currency", customer:"Customer type", continue:"Continue to platform", free:"Free Core is the free foundation", available:"Foundation available", planned:"Planned – not active yet", products:"Suggested areas", note:"Country and currency are preferences only. Availability, taxes and payments require confirmation against local requirements.", personal:"Personal", business:"Business", enterprise:"Enterprise", education:"Education", developer:"Developer", freelancer:"Freelancer", core:"WORLD CORE X", workspace:"Personal workspace", ai:"AI Workforce", market:"Market Intelligence", commerce:"Marketplace & digital services", region:"Selected market", all:"View product catalogue" },
  de: { eyebrow:"GLOBALE EINSTIEGSSEITE", title:"Richten Sie Ihre", accent:"Plattformwelt ein.", intro:"Wählen Sie Land, Sprache, Währung und Kundentyp. Die Umgebung passt sich an.", country:"Land / Markt", language:"Sprache", currency:"Währung", customer:"Kundentyp", continue:"Zur Plattform", free:"Free Core ist die kostenlose Basis", available:"Basis verfügbar", planned:"Geplant – noch nicht aktiv", products:"Empfohlene Bereiche", note:"Land und Währung sind Einstellungen. Verfügbarkeit, Steuern und Zahlungen müssen lokal bestätigt werden.", personal:"Privat", business:"Unternehmen", enterprise:"Enterprise", education:"Bildung", developer:"Entwickler", freelancer:"Freiberufler", core:"WORLD CORE X", workspace:"Persönlicher Arbeitsbereich", ai:"AI Workforce", market:"Marktintelligenz", commerce:"Marktplatz und digitale Dienste", region:"Ausgewählter Markt", all:"Produktkatalog anzeigen" },
  es: { eyebrow:"ACCESO GLOBAL", title:"Configura tu", accent:"espacio digital.", intro:"Elige país, idioma, moneda y tipo de cliente. La experiencia se adapta a tus necesidades.", country:"País / mercado", language:"Idioma", currency:"Moneda", customer:"Tipo de cliente", continue:"Entrar en la plataforma", free:"Free Core es la base gratuita", available:"Base disponible", planned:"Planificado – aún no activo", products:"Áreas recomendadas", note:"El país y la moneda son preferencias. La disponibilidad, los impuestos y los pagos deben confirmarse localmente.", personal:"Personal", business:"Empresa", enterprise:"Enterprise", education:"Educación", developer:"Desarrollador", freelancer:"Autónomo", core:"WORLD CORE X", workspace:"Espacio personal", ai:"AI Workforce", market:"Inteligencia de mercado", commerce:"Marketplace y servicios digitales", region:"Mercado seleccionado", all:"Ver catálogo de productos" },
  fr: { eyebrow:"ACCÈS GLOBAL", title:"Configurez votre", accent:"espace numérique.", intro:"Choisissez votre pays, votre langue, votre devise et votre profil client. L’expérience s’adapte à vos besoins.", country:"Pays / marché", language:"Langue", currency:"Devise", customer:"Type de client", continue:"Accéder à la plateforme", free:"Free Core est la base gratuite", available:"Base disponible", planned:"Prévu – pas encore actif", products:"Domaines suggérés", note:"Le pays et la devise sont des préférences. La disponibilité, les taxes et les paiements doivent être confirmés localement.", personal:"Personnel", business:"Entreprise", enterprise:"Enterprise", education:"Éducation", developer:"Développeur", freelancer:"Indépendant", core:"WORLD CORE X", workspace:"Espace personnel", ai:"AI Workforce", market:"Intelligence de marché", commerce:"Marketplace et services numériques", region:"Marché sélectionné", all:"Voir le catalogue" }
};
const currencies = "AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWG".split(" ");
const customerTypes: CustomerType[] = ["personal","business","enterprise","education","developer","freelancer"];

function readSaved(key: string, fallback: string): string {
  try { return localStorage.getItem("worldcore.entry."+key) || fallback; } catch { return fallback; }
}
function save(key: string, value: string) {
  try { localStorage.setItem("worldcore.entry."+key, value); } catch { /* storage may be unavailable */ }
}

export default function GlobalEntry({ onContinue }: { onContinue: () => void }) {
  const browserLocale = typeof navigator !== "undefined" ? navigator.language : "cs-CZ";
  const localeGuess = (browserLocale.slice(0,2) as Locale);
  const initialLocale: Locale = ["cs","en","de","es","fr"].includes(localeGuess) ? localeGuess : "en";
  const browserCountry = (browserLocale.match(/-([A-Z]{2})(?:-|$)/i)?.[1] || "CZ").toUpperCase();
  const [country,setCountry] = useState(()=>{ const saved=readSaved("country",browserCountry); return countryCodes.includes(saved) ? saved : (countryCodes.includes(browserCountry) ? browserCountry : "CZ"); });
  const [locale,setLocale] = useState<Locale>(()=>{ const saved=readSaved("locale",initialLocale); return ["cs","en","de","es","fr"].includes(saved) ? saved as Locale : initialLocale; });
  const [currency,setCurrency] = useState(()=>{ const saved=readSaved("currency",currencyByCountry[browserCountry] || "USD"); return currencies.includes(saved) ? saved : (currencyByCountry[browserCountry] || "USD"); });
  const [customer,setCustomer] = useState<CustomerType>(()=>{ const saved=readSaved("customer","personal"); return customerTypes.includes(saved as CustomerType) ? saved as CustomerType : "personal"; });
  const t = translations[locale] || translations.en;
  const countryOptions = useMemo(()=>{ const names=new Intl.DisplayNames([locale],{type:"region"}); return countryCodes.map(code=>({code,name:names.of(code) || code})).sort((a,b)=>a.name.localeCompare(b.name,locale)); },[locale]);
  const countryDisplayName = useMemo(()=>new Intl.DisplayNames([locale],{type:"region"}).of(country) || country,[locale,country]);
  useEffect(()=>{ save("country",country); save("locale",locale); save("currency",currency); save("customer",customer); save("context",JSON.stringify({country,locale,currency,customer})); },[country,locale,currency,customer]);
  function changeCountry(next: string) { setCountry(next); setCurrency(currencyByCountry[next] || "USD"); }
  function enterWorkspace() {
    const context={country,locale,currency,customer};
    save("country",country); save("locale",locale); save("currency",currency); save("customer",customer); save("context",JSON.stringify(context));
    onContinue();
  }
  const customerLabel = t[customer];
  const recommendations: Record<CustomerType,string[]> = {
    personal:[t.workspace,t.ai,t.market,t.commerce],
    business:["WORLD BUSINESS OS",t.ai,t.market,t.commerce],
    enterprise:["WORLD BUSINESS OS","WORLD SECURITY & TRUST","WORLD CLOUD & API",t.market],
    education:["WORLD EDUCATION & WORK",t.ai,t.workspace,t.commerce],
    developer:["WORLD CLOUD & DEVELOPER","WORLD API & INTEGRATIONS","WORLD PLUGIN MARKETPLACE",t.ai],
    freelancer:[t.workspace,t.ai,"WORLD BUSINESS OS",t.commerce]
  };
  return <section className="global-entry" aria-labelledby="global-entry-title" id="global-entry">
    <div className="global-entry-shell">
      <div className="global-entry-copy">
        <span className="global-entry-eyebrow">{t.eyebrow}</span>
        <h2 id="global-entry-title">{t.title}<br/><em>{t.accent}</em></h2>
        <p>{t.intro}</p>
        <div className="global-entry-market"><span className="entry-globe">◎</span><span>{t.region}: <strong>{countryDisplayName}</strong></span><span className="entry-market-code">{country} · {currency}</span></div>
      </div>
      <div className="global-entry-controls">
        <label>{t.country}<select value={country} onChange={e=>changeCountry(e.target.value)}>{countryOptions.map(item=><option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}</select></label>
        <label>{t.language}<select value={locale} onChange={e=>setLocale(e.target.value as Locale)}><option value="cs">Čeština</option><option value="en">English</option><option value="de">Deutsch</option><option value="es">Español</option><option value="fr">Français</option></select></label>
        <label>{t.currency}<select value={currency} onChange={e=>setCurrency(e.target.value)}>{currencies.map(code=><option key={code} value={code}>{code}</option>)}</select></label>
        <label>{t.customer}<select value={customer} onChange={e=>setCustomer(e.target.value as CustomerType)}>{customerTypes.map(type=><option key={type} value={type}>{t[type]}</option>)}</select></label>
        <button type="button" className="global-entry-submit" onClick={enterWorkspace}>{t.continue}<span>→</span></button>
        <small>{t.note}</small>
      </div>
    </div>
    <div className="global-entry-recommendation-heading"><strong>{t.products} · {customerLabel}</strong><span>{t.region}: {country}</span></div>
    <div className="global-entry-products">
      <div className="global-entry-product active"><span>01</span><div><strong>{t.core}</strong><small>{t.available}</small></div><b>FREE</b></div>
      {recommendations[customer].map((name,index)=><div className="global-entry-product" key={`${customer}-${name}-${index}`}><span>{String(index+2).padStart(2,"0")}</span><div><strong>{name}</strong><small>{t.planned}</small></div><b>SOON</b></div>)}
    </div>
    <div className="global-entry-foot"><span>{t.free}</span><a href="#produkty">{t.all} ↗</a></div>
  </section>;
}
