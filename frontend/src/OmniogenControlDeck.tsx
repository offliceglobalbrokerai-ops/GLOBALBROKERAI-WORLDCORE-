import { useMemo, useState } from "react";

type View = "overview" | "intent" | "impact" | "continuity" | "passport";

const features = [
  { id: "intent", title: "Mission Envelope", tag: "NOVÝ KONCEPT", description: "Každý úkol dostane účel, rozsah oprávnění, povolené zdroje, limit a datum vypršení. Agent nesmí rozšířit zadání sám.", state: "INTERAKTIVNÍ NÁVRH" },
  { id: "impact", title: "Impact Preview", tag: "PŘED AKCÍ", description: "Před provedením změny zobrazí dotčené systémy, rizika, vratnost a požadované schválení. V tomto panelu jde o lokální simulaci.", state: "SIMULACE" },
  { id: "continuity", title: "Continuity Capsule", tag: "PŘENOSITELNOST", description: "Přenosný balíček pracovního kontextu: cíle, rozhodnutí, otevřené úkoly a omezení. Bez hesel, tokenů a tajných klíčů.", state: "LOKÁLNÍ UKÁZKA" },
  { id: "passport", title: "Proof-of-Function Passport", tag: "DŮKAZ SCHOPNOSTÍ", description: "U každé funkce rozlišuje: existuje v kódu, má API, má testy, prošla testy a je dostupná v provozu. Žádné falešné zelené stavy.", state: "KATALOG STAVŮ" }
] as const;

const css = `
.omni-deck{color:#eaf2ff;background:linear-gradient(145deg,#071426,#0b1e35 60%,#102b49);border:1px solid #244767;border-radius:22px;padding:24px;margin:26px 0;box-shadow:0 18px 55px #02091666}
.omni-deck *{box-sizing:border-box}.omni-top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}
.omni-kicker{font-size:10px;letter-spacing:2px;color:#70b9ee;font-weight:800}.omni-deck h2{font-size:clamp(23px,3vw,34px);margin:7px 0;color:#f5f9ff}.omni-sub{color:#a8bdd2;font-size:13px;max-width:680px;line-height:1.6}
.omni-live{border:1px solid #315675;border-radius:999px;padding:8px 12px;color:#a8d7f7;font-size:10px;letter-spacing:1px}
.omni-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:22px 0}
.omni-metric{background:#102944;border:1px solid #244666;border-radius:13px;padding:14px}.omni-metric strong{display:block;font-size:25px;color:#fff}.omni-metric span{font-size:10px;color:#9eb8d0;letter-spacing:1px}
.omni-nav{display:flex;gap:7px;flex-wrap:wrap;border-bottom:1px solid #29445f;padding-bottom:13px;margin-bottom:18px}
.omni-nav button,.omni-action{border:1px solid #345674;background:#102944;color:#c9dced;border-radius:10px;padding:9px 13px;font-size:12px;cursor:pointer}
.omni-nav button[aria-pressed=true]{background:#d5ecff;color:#09213a;border-color:#d5ecff;font-weight:800}
.omni-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.omni-card{background:#0d223a;border:1px solid #294966;border-radius:15px;padding:17px;min-width:0}
.omni-card h3{margin:8px 0;color:#f2f7fc;font-size:17px}.omni-card p{color:#a9bfd3;font-size:12px;line-height:1.6;margin:7px 0 13px}
.omni-tag{font-size:9px;color:#7dc9f7;letter-spacing:1.3px;font-weight:800}.omni-state{font-size:9px;color:#c6d9e8;border:1px solid #3b5b75;border-radius:99px;padding:5px 8px;display:inline-block}
.omni-card-head{display:flex;justify-content:space-between;gap:8px;align-items:center}
.omni-detail{background:#0b1c30;border:1px solid #31516d;border-radius:15px;padding:18px}
.omni-row{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid #203b54;padding:11px 0;font-size:12px}.omni-row span{color:#9db6cc}.omni-row strong{color:#eaf5ff;text-align:right}
.omni-field{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:12px 0;color:#d7e7f5;font-size:12px}
.omni-field input{accent-color:#69b8ed;width:17px;height:17px}
.omni-bar{height:8px;background:#1a3550;border-radius:10px;overflow:hidden;margin:10px 0}.omni-bar i{display:block;height:100%;background:linear-gradient(90deg,#4c9bd1,#8ad6e8);border-radius:10px}
.omni-note{font-size:10px;color:#819db6;line-height:1.6;margin-top:16px}
.omni-action{background:#d7edff;color:#09223b;border:0;font-weight:800;margin-top:12px}
@media(max-width:700px){.omni-deck{padding:16px}.omni-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.omni-grid{grid-template-columns:1fr}.omni-row{align-items:flex-start}}
`;

export default function OmniogenControlDeck() {
  const [view, setView] = useState<View>("overview");
  const [externalWrite, setExternalWrite] = useState(false);
  const [personalData, setPersonalData] = useState(false);
  const [moneyAction, setMoneyAction] = useState(false);
  const [approval, setApproval] = useState(true);
  const [goal, setGoal] = useState("Bezpečně dokončit úkol bez rozšíření oprávnění.");
  const risk = useMemo(() => 12 + (externalWrite ? 28 : 0) + (personalData ? 24 : 0) + (moneyAction ? 31 : 0) - (approval ? 12 : 0), [externalWrite, personalData, moneyAction, approval]);
  const riskLabel = risk < 25 ? "NÍZKÉ" : risk < 55 ? "STŘEDNÍ" : "VYSOKÉ";
  const exportCapsule = () => {
    const payload = { format: "omniogen-continuity-capsule", version: 1, created_at: new Date().toISOString(), goal, pending_items: ["Napojit schválené API", "Doplnit testy a provozní důkazy"], constraints: ["Bez automatického placeného fallbacku", "Žádné tajné klíče v exportu"], approvals_required: ["externí zápis", "osobní data", "finanční akce"] };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "omniogen-continuity-capsule.json"; a.click(); URL.revokeObjectURL(url);
  };
  return <section className="omni-deck" aria-label="OMNIOGEN control deck">
    <style>{css}</style>
    <div className="omni-top"><div><div className="omni-kicker">OMNIOGEN / WORLD CORE X</div><h2>Autonomní řídicí centrum</h2><div className="omni-sub">Jedno místo pro řízení AI, lidí, oprávnění a důkazů. Nejdřív záměr a hranice, potom akce. Panel rozlišuje návrh, simulaci a skutečně ověřenou funkci.</div></div><span className="omni-live">LOCAL CONTROL SURFACE · PREVIEW</span></div>
    <div className="omni-metrics"><div className="omni-metric"><strong>04</strong><span>ODLIŠUJÍCÍ MODULY</span></div><div className="omni-metric"><strong>01</strong><span>JEDEN ZÁMĚR</span></div><div className="omni-metric"><strong>{risk}</strong><span>SIMULOVANÉ RIZIKO</span></div><div className="omni-metric"><strong>0</strong><span>NEOVĚŘENÝCH ÚSPĚCHŮ</span></div></div>
    <nav className="omni-nav" aria-label="OMNIOGEN moduly">
      {([{id:"overview",label:"Přehled"},{id:"intent",label:"Záměr a hranice"},{id:"impact",label:"Dopad před akcí"},{id:"continuity",label:"Kontinuita"},{id:"passport",label:"Pas důkazů funkcí"}] as const).map(item=><button key={item.id} type="button" aria-pressed={view===item.id} onClick={()=>setView(item.id)}>{item.label}</button>)}
    </nav>
    {view==="overview" && <div className="omni-grid">{features.map(f=><article className="omni-card" key={f.id}><div className="omni-card-head"><span className="omni-tag">{f.tag}</span><span className="omni-state">{f.state}</span></div><h3>{f.title}</h3><p>{f.description}</p><button className="omni-action" type="button" onClick={()=>setView(f.id)}>Otevřít modul →</button></article>)}</div>}
    {view==="intent" && <div className="omni-detail"><div className="omni-tag">01 / MISSION ENVELOPE</div><h3>Nejdřív definuj, co agent smí udělat</h3><label className="omni-field" style={{display:"block"}}>Účel úkolu<textarea value={goal} onChange={e=>setGoal(e.target.value)} rows={3} style={{display:"block",width:"100%",marginTop:8,background:"#07182a",color:"#eaf2ff",border:"1px solid #365673",borderRadius:9,padding:12}} /></label><div className="omni-row"><span>Rozsah</span><strong>Jen výše uvedený účel</strong></div><div className="omni-row"><span>Výchozí oprávnění</span><strong>Čtení; zápis zakázán</strong></div><div className="omni-row"><span>Rozšíření úkolu</span><strong>Vyžaduje nové schválení</strong></div><div className="omni-row"><span>Vypršení</span><strong>Po dokončení nebo zrušení</strong></div><p className="omni-note">Toto je návrh uživatelského rozhraní. V této verzi se záměr ukládá pouze do stavu obrazovky; backendové vynucení zatím není připojeno.</p></div>}
    {view==="impact" && <div className="omni-detail"><div className="omni-tag">02 / IMPACT PREVIEW</div><h3>Simulace rizika před spuštěním</h3><p className="omni-sub">Zapni typ akce a sleduj, jak se mění požadované zabezpečení.</p><label className="omni-field">Zápis do externího systému<input type="checkbox" checked={externalWrite} onChange={e=>setExternalWrite(e.target.checked)} /></label><label className="omni-field">Práce s osobními údaji<input type="checkbox" checked={personalData} onChange={e=>setPersonalData(e.target.checked)} /></label><label className="omni-field">Finanční nebo platební akce<input type="checkbox" checked={moneyAction} onChange={e=>setMoneyAction(e.target.checked)} /></label><label className="omni-field">Vyžadovat lidské schválení<input type="checkbox" checked={approval} onChange={e=>setApproval(e.target.checked)} /></label><div className="omni-row"><span>Riziková úroveň</span><strong>{riskLabel} · {risk}/100</strong></div><div className="omni-bar"><i style={{width:Math.min(100,Math.max(0,risk))+"%"}} /></div><div className="omni-row"><span>Další krok</span><strong>{moneyAction||personalData||externalWrite?"Pozastavit do schválení":"Lze pokračovat v lokální simulaci"}</strong></div><p className="omni-note">Výpočet je demonstrativní, nikoli bezpečnostní certifikace ani skutečné blokování operací.</p></div>}
    {view==="continuity" && <div className="omni-detail"><div className="omni-tag">03 / CONTINUITY CAPSULE</div><h3>Přenes práci bez přenášení tajemství</h3><p className="omni-sub">Export obsahuje cíle, otevřené položky a pravidla. Neobsahuje přístupové tokeny, hesla ani klíče.</p><div className="omni-row"><span>Aktuální cíl</span><strong>{goal}</strong></div><div className="omni-row"><span>Otevřené položky</span><strong>2</strong></div><div className="omni-row"><span>Bezpečnostní omezení</span><strong>2</strong></div><button className="omni-action" type="button" onClick={exportCapsule}>Exportovat přenosný balíček JSON</button><p className="omni-note">Export se vytvoří lokálně v prohlížeči. Import a synchronizace mezi zařízeními nejsou zatím napojeny.</p></div>}
    {view==="passport" && <div className="omni-detail"><div className="omni-tag">04 / PROOF-OF-FUNCTION PASSPORT</div><h3>Pravdivý stav každé funkce</h3>{[{n:"Uživatelské rozhraní",s:"PŘÍTOMNO V NÁVRHU"},{n:"Lokální simulace dopadu",s:"FUNKČNÍ V TOMTO PANELU"},{n:"API vynucení záměru",s:"NEOVĚŘENO"},{n:"Audit důkazů a podpis",s:"NEOVĚŘENO"},{n:"Více zařízení / synchronizace",s:"NEOVĚŘENO"},{n:"Nezávislé bezpečnostní testy",s:"NEPROVEDENO"}].map(x=><div className="omni-row" key={x.n}><span>{x.n}</span><strong>{x.s}</strong></div>)}<p className="omni-note">OMNIOGEN nesmí označit funkci jako hotovou jen proto, že existuje tlačítko. Stav HOTOVO vyžaduje implementaci, API, testy a provozní důkaz.</p></div>}
    <div className="omni-note">STAV: interaktivní frontendový prototyp vložený do WORLDCORE IDE. Novost jednotlivých principů není právně ani celosvětově prokázána; cílem je odlišující integrovaný pracovní postup.</div>
  </section>;
}
