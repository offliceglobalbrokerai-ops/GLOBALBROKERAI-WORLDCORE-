import { useEffect, useState } from "react";
import { api, type MissionContract } from "./api";
import OmniogenEvidenceLedger from "./OmniogenEvidenceLedger";

type Props = { onMissionCreated?: () => void };
type Module = { id: string; title: string; tag: string; description: string; state: string };

const modules: Module[] = [
  { id: "intent", title: "Mission Envelope", tag: "ŘÍZENÍ ZÁMĚRU", description: "Účel, povolené schopnosti, zakázané akce, expirace a pevné limity. Kontrakt je uložený v SQLite a kontroluje se na serveru.", state: "LIVE API" },
  { id: "impact", title: "Impact Preview", tag: "PŘED AKCÍ", description: "Rozpočty kroků, nákladů a dopadu. Překročení limitu server zamítne.", state: "SERVER POLICY" },
  { id: "continuity", title: "Continuity Capsule", tag: "PŘENOSITELNOST", description: "Přenosný pracovní kontext bez hesel, tokenů a tajných klíčů.", state: "LOKÁLNÍ EXPORT" },
  { id: "passport", title: "Proof-of-Function Passport", tag: "DŮKAZY", description: "Rozlišuje implementaci, API, testy a provozní důkaz. Neověřené funkce nejsou označeny jako hotové.", state: "EVIDENCE STATUS" },
  { id: "twin", title: "Reality Twin", tag: "PŘEDPOVĚĎ", description: "Model dopadů a závislostí před změnou. Zatím návrhová vrstva.", state: "PLÁNOVÁNO" },
  { id: "redteam", title: "Adversarial Rehearsal", tag: "ODOLNOST", description: "Testy podvržených instrukcí, chyb nástrojů a ztráty oprávnění.", state: "TESTY KONTRAKTU" },
  { id: "recovery", title: "Recovery Proof", tag: "OBNOVA", description: "Kontrolní body a ověřené postupy návratu. Backendový recovery engine zatím není připojen.", state: "PLÁNOVÁNO" },
  { id: "governor", title: "Autonomy Governor", tag: "ROZPOČET AUTONOMIE", description: "Serverové limity kroků, nákladů a dopadu bez automatického navýšení.", state: "ČÁSTEČNĚ LIVE" }
];

const css = `
.omni-deck{color:#eaf2ff;background:linear-gradient(145deg,#071426,#0b1e35 60%,#102b49);border:1px solid #244767;border-radius:22px;padding:24px;margin:26px 0;box-shadow:0 18px 55px #02091666}
.omni-deck *{box-sizing:border-box}.omni-top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}
.omni-kicker{font-size:10px;letter-spacing:2px;color:#70b9ee;font-weight:800}.omni-deck h2{font-size:clamp(23px,3vw,34px);margin:7px 0;color:#f5f9ff}.omni-sub{color:#a8bdd2;font-size:13px;max-width:680px;line-height:1.6}
.omni-live{border:1px solid #315675;border-radius:999px;padding:8px 12px;color:#a8d7f7;font-size:10px;letter-spacing:1px}
.omni-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:18px}
.omni-card,.omni-detail{background:#0d223a;border:1px solid #294966;border-radius:15px;padding:17px;min-width:0}
.omni-card h3,.omni-detail h3{margin:8px 0;color:#f2f7fc;font-size:17px}.omni-card p,.omni-detail p{color:#a9bfd3;font-size:12px;line-height:1.6;margin:7px 0 13px}
.omni-tag{font-size:9px;color:#7dc9f7;letter-spacing:1.3px;font-weight:800}.omni-state{font-size:9px;color:#c6d9e8;border:1px solid #3b5b75;border-radius:99px;padding:5px 8px;display:inline-block}
.omni-card-head{display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap}
.omni-nav{display:flex;gap:7px;flex-wrap:wrap;border-bottom:1px solid #29445f;padding-bottom:13px;margin:18px 0}
.omni-nav button,.omni-action{border:1px solid #345674;background:#102944;color:#c9dced;border-radius:10px;padding:9px 13px;font-size:12px;cursor:pointer}
.omni-nav button[aria-pressed=true]{background:#d5ecff;color:#09213a;border-color:#d5ecff;font-weight:800}
.omni-action{background:#d7edff;color:#09223b;border:0;font-weight:800;margin:8px 8px 0 0}
.omni-field{display:block;color:#d7e7f5;font-size:12px;margin:12px 0}.omni-field input,.omni-field textarea{display:block;width:100%;margin-top:6px;background:#07182a;color:#eaf2ff;border:1px solid #365673;border-radius:9px;padding:10px}
.omni-row{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid #203b54;padding:10px 0;font-size:12px}.omni-row span{color:#9db6cc}.omni-row strong{color:#eaf5ff;text-align:right;overflow-wrap:anywhere}
.omni-note{font-size:10px;color:#819db6;line-height:1.6;margin-top:16px}.omni-alert{background:#42252b;border:1px solid #84434c;color:#ffdce0;padding:10px;border-radius:10px;font-size:12px;margin:12px 0}
.omni-success{background:#12372f;border:1px solid #286453;color:#c9f5e5;padding:10px;border-radius:10px;font-size:12px;margin:12px 0}
.omni-contract{border:1px solid #3a5c78;background:#091b2d;padding:13px;border-radius:12px;margin-top:12px}
@media(max-width:700px){.omni-deck{padding:16px}.omni-grid{grid-template-columns:1fr}.omni-row{align-items:flex-start}}
`;

export default function OmniogenControlDeck({ onMissionCreated }: Props) {
  const [view, setView] = useState("overview");
  const [purpose, setPurpose] = useState("Bezpečně dokončit úkol bez rozšíření oprávnění.");
  const [missions, setMissions] = useState<MissionContract[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function loadMissions() {
    try {
      const result = await api.missions();
      setMissions(result.missions);
      if (!selectedId && result.missions.length) setSelectedId(result.missions[0].mission_id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nelze načíst mission contracts.");
    }
  }

  useEffect(() => { void loadMissions(); }, []);

  const selected = missions.find((item) => item.mission_id === selectedId) ?? null;

  async function createMission() {
    setLoading(true); setError(""); setMessage("");
    try {
      const expiry = new Date(Date.now() + 60 * 60 * 1000).toISOString();
      const created = await api.createMission({
        module_id: "worldcore.ai-runtime",
        purpose,
        capabilities: ["ai.execute"],
        forbidden_actions: ["external_write", "financial_transfer", "delete"],
        expires_at: expiry,
        max_steps: 8,
        max_cost_units: 0,
        max_impact_units: 0
      });
      setMissions((current) => [created, ...current]);
      setSelectedId(created.mission_id);
      setMessage("Mission Contract uložen. Server ověřil aktivní modul a udělenou schopnost ai.execute.");
      onMissionCreated?.();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Vytvoření kontraktu selhalo.");
    } finally { setLoading(false); }
  }

  async function authorize() {
    if (!selected) return;
    setLoading(true); setError(""); setMessage("");
    try {
      const result = await api.authorizeMission(selected.mission_id, {
        capability: "ai.execute", action: "ai.task.execute", steps: 1
      });
      setMissions((current) => current.map((item) => item.mission_id === selected.mission_id ? result.mission : item));
      setMessage("Server povolil akci a atomicky odečetl jeden krok z rozpočtu.");
      onMissionCreated?.();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Server akci zamítl.");
      await loadMissions();
    } finally { setLoading(false); }
  }

  async function revoke() {
    if (!selected) return;
    setLoading(true); setError(""); setMessage("");
    try {
      await api.revokeMission(selected.mission_id);
      await loadMissions();
      setMessage("Kontrakt byl odvolán. Další autorizace bude zamítnuta.");
      onMissionCreated?.();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Odvolání kontraktu selhalo.");
    } finally { setLoading(false); }
  }

  return <section className="omni-deck" aria-label="OMNIOGEN control deck">
    <style>{css}</style>
    <div className="omni-top">
      <div><div className="omni-kicker">OMNIOGEN / WORLD CORE X</div><h2>Autonomní řídicí centrum</h2><div className="omni-sub">Záměr, oprávnění a limity se kontrolují na serveru. Každý AI úkol lze navázat na uložený Mission Contract; bez něj zůstává standardní kernelové oprávnění.</div></div>
      <span className="omni-live">LIVE API · SQLITE · KERNEL POLICY</span>
    </div>
    <OmniogenEvidenceLedger />
    <div className="omni-nav" aria-label="OMNIOGEN moduly">
      <button type="button" aria-pressed={view === "overview"} onClick={() => setView("overview")}>Přehled</button>
      <button type="button" aria-pressed={view === "intent"} onClick={() => setView("intent")}>Mission Contract</button>
    </div>
    {view === "overview" && <div className="omni-grid">{modules.map((item) => <article className="omni-card" key={item.id}>
      <div className="omni-card-head"><span className="omni-tag">{item.tag}</span><span className="omni-state">{item.state}</span></div>
      <h3>{item.title}</h3><p>{item.description}</p>
      <button className="omni-action" type="button" onClick={() => setView(item.id === "intent" || item.id === "governor" ? "intent" : "overview")}>{item.id === "intent" || item.id === "governor" ? "Otevřít řízení →" : "Přehled modulu"}</button>
    </article>)}</div>}
    {view === "intent" && <div className="omni-detail">
      <div className="omni-tag">01 / SERVER-ENFORCED MISSION ENVELOPE</div>
      <h3>Vytvořit omezený kontrakt pro AI runtime</h3>
      <label className="omni-field">Účel úkolu<textarea rows={3} value={purpose} onChange={(event) => setPurpose(event.target.value)} /></label>
      <div className="omni-row"><span>Modul</span><strong>worldcore.ai-runtime</strong></div>
      <div className="omni-row"><span>Povolená schopnost</span><strong>ai.execute</strong></div>
      <div className="omni-row"><span>Zakázané akce</span><strong>externí zápis · finance · mazání</strong></div>
      <div className="omni-row"><span>Expirace</span><strong>60 minut od vytvoření</strong></div>
      <div className="omni-row"><span>Limity</span><strong>8 kroků · náklady 0 · dopad 0</strong></div>
      <button className="omni-action" type="button" disabled={loading || !purpose.trim()} onClick={() => void createMission()}>{loading ? "Pracuji…" : "Vytvořit a uložit kontrakt"}</button>
      {missions.length > 0 && <div className="omni-contract">
        <label className="omni-field">Uložené kontrakty<select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>{missions.map((item) => <option key={item.mission_id} value={item.mission_id}>{item.status.toUpperCase()} · {item.purpose.slice(0, 55)}</option>)}</select></label>
        {selected && <>
          <div className="omni-row"><span>Stav</span><strong>{selected.status.toUpperCase()}</strong></div>
          <div className="omni-row"><span>Využité kroky</span><strong>{selected.used_steps}/{selected.max_steps}</strong></div>
          <div className="omni-row"><span>ID kontraktu</span><strong>{selected.mission_id}</strong></div>
          <button className="omni-action" type="button" disabled={loading || selected.status !== "active"} onClick={() => void authorize()}>Otestovat serverové povolení</button>
          <button className="omni-action" type="button" disabled={loading || selected.status !== "active"} onClick={() => void revoke()}>Odvolat kontrakt</button>
        </>}
      </div>}
      {error && <div className="omni-alert" role="alert">{error}</div>}
      {message && <div className="omni-success" role="status">{message}</div>}
      <p className="omni-note">AI úloha navázaná na tento kontrakt se před spuštěním znovu ověří proti aktuálnímu stavu kernelu a atomicky spotřebuje krok. Odebrání kernelového oprávnění nebo odvolání kontraktu další spuštění zablokuje.</p>
    </div>}
  </section>;
}
