import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type ImpactPreviewResult, type MissionContract, type Plugin, type Task, type KernelEvent } from "./api";
import OmniogenEvidenceLedger from "./OmniogenEvidenceLedger";
import OmniogenImpactPreview from "./OmniogenImpactPreview";

type Props = { onMissionCreated?: () => void };
type Module = { id: string; title: string; domain: string; description: string; advantage: string; status: "LIVE" | "PARTIAL" | "DESIGN"; capabilities: string[]; completedCapabilities?: string[] };

const modules: Module[] = [
  { id: "mission", title: "Mission Contract", domain: "INTENT & AUTHORITY", description: "Každý úkol dostane explicitní účel, seznam schopností, zakázané akce, expiraci a rozpočet.", advantage: "Oprávnění se kontrolují na serveru před autorizací a spotřeba rozpočtu se ukládá atomicky.", status: "LIVE", capabilities: ["Účel a rozsah úkolu", "Schopnosti a zakázané akce", "Expirace kontraktu", "Limity kroků, nákladů a dopadu"] },
  { id: "evidence", title: "Execution Evidence", domain: "PROOF & AUDIT", description: "Každá životní událost kontraktu vytváří navázaný důkazní záznam.", advantage: "SHA-256 řetězec lze znovu přepočítat a odhalit pozměnění jednotlivého záznamu.", status: "LIVE", capabilities: ["Záznam vytvoření a autorizace", "Záznam zamítnutí a odvolání", "Ověření integrity řetězce", "Historie a hash každé události"] },
  { id: "governor", title: "Autonomy Governor", domain: "AUTONOMY LIMITS", description: "Pevné limity autonomie, které agent nesmí sám navýšit.", advantage: "Rozpočet kroků, nákladů a dopadu vynucuje serverová autorizační vrstva.", status: "LIVE", capabilities: ["Počet kroků", "Nákladové jednotky", "Jednotky dopadu", "Zamítnutí překročení limitu"] },
  { id: "impact", title: "Impact Preview", domain: "PRE-ACTION ANALYSIS", description: "Deterministické posouzení plánu před akcí včetně oprávnění, rozpočtu, rizika a tranzitivního dependency graphu.", advantage: "Server počítá upstream/downstream vazby, kritické závislosti a rozsah dopadu; neplatný graf blokuje posouzení a rizikové plány vyžadují jednorázové schválení přesného SHA-256 plánu.", status: "LIVE", capabilities: ["Serverové posouzení podporovaných typů akcí", "Kontrola Mission Contractu, schopnosti a zakázaných operací", "Kontrola zbývajících limitů kroků, nákladů a dopadu", "Rizikové faktory, bodové hodnocení a mitigace", "Tranzitivní upstream/downstream dependency graph", "Kritické závislosti a upozornění na cyklické vazby", "Blokace neplatného grafu a eskalace rizika širokého dopadu", "Lidské schválení přesného plánu s 15minutovou platností", "Jednorázové použití schválení a důkazní záznam", "Omezení promptu a uložení pouze jeho SHA-256 otisku; automatický inventář běžících služeb a skutečné měření dopadu jsou další fáze"] },
  { id: "rehearsal", title: "Adversarial Rehearsal", domain: "RED TEAM", description: "Provádí zkoušky odolnosti agentů, politik a nástrojů.", advantage: "Stejné scénáře lze přehrávat při každé změně politiky a porovnávat výsledky.", status: "DESIGN", capabilities: ["Podvržené instrukce", "Rozšíření oprávnění", "Chybné výstupy nástrojů", "Souběžné změny a ztráta identity"] },
  { id: "recovery", title: "Recovery Proof", domain: "RESILIENCE", description: "Ověřuje, zda existuje skutečně použitelný postup obnovy.", advantage: "Dokončení úlohy lze podmínit ověřeným checkpointem a obnovovacím postupem.", status: "DESIGN", capabilities: ["Kontrolní body", "Test obnovy", "Kompenzační akce", "Blokace neověřeného nasazení"] },
  { id: "workforce", title: "AI Workforce", domain: "AGENT ORCHESTRATION", description: "Řízení AI úloh, historie běhů a bezpečné opakování selhaných úloh.", advantage: "Každý pokus zachovává identitu úlohy, znovu ověřuje Mission Contract a u externího poskytovatele vyžaduje nové jednorázové schválení přesného plánu.", status: "PARTIAL", completedCapabilities: ["Evidence AI úloh a historie pokusů", "Přiřazení poskytovatele a modelu", "Navázání Mission Contractu", "Opakování lokálních úloh", "Nové Impact Preview pro externí opakování"], capabilities: ["Evidence AI úloh a historie pokusů", "Přiřazení poskytovatele a modelu", "Navázání Mission Contractu", "Opakování lokálních úloh", "Nové Impact Preview pro externí opakování", "Víceagentní delegování a zděděné scope – další fáze"] },
  { id: "plugins", title: "Plugin Control Plane", domain: "TOOLS & CONNECTORS", description: "Centrální katalog pluginů, správa oprávnění a audit změn.", advantage: "Každý požadavek ověřuje OMEGA proti stavu pluginu, manifestu, udělenému oprávnění a rozpočtu Mission Contractu; autorizace se zapisuje do důkazního řetězce.", status: "PARTIAL", completedCapabilities: ["Registr a obnova manifestů", "Výchozí zákaz oprávnění", "Zapnutí a vypnutí pluginu", "Udělení a odebrání oprávnění", "OMEGA autorizace navázaná na Mission Contract"], capabilities: ["Registr a obnova manifestů", "Výchozí zákaz oprávnění", "Zapnutí a vypnutí pluginu", "Udělení a odebrání oprávnění", "OMEGA autorizace navázaná na Mission Contract", "Tenant runtime: instalace balíčku, Mission Contract a spuštění přes externí launcher; OS izolace zatím není ověřena"] },
  { id: "continuity", title: "Continuity Capsule", domain: "PORTABLE CONTEXT", description: "Přenositelný kontext práce bez přenosu tajných klíčů a přístupových tokenů.", advantage: "Projekt lze bezpečně předat jinému runtime bez ztráty omezení a rozhodnutí.", status: "DESIGN", capabilities: ["Cíle a rozhodnutí", "Otevřené úkoly", "Závislosti a omezení", "Podepsaný export"] },
  { id: "reality", title: "Reality Twin", domain: "SCENARIO ENGINE", description: "Simuluje změny systému a jejich dopady před nasazením.", advantage: "Porovnání předpokládaného a skutečného výsledku vytvoří zpětnou vazbu pro řízení.", status: "DESIGN", capabilities: ["Scénáře změn", "Model závislostí", "Predikce dopadu", "Porovnání s realitou"] },
  { id: "passport", title: "Proof-of-Function Passport", domain: "FUNCTIONAL PROOF", description: "Každá funkce má stav návrhu, implementace, API, testu a provozního důkazu.", advantage: "Systém nedovolí zaměnit existenci obrazovky za ověřenou funkčnost.", status: "DESIGN", capabilities: ["Implementační důkaz", "API důkaz", "Testovací důkaz", "Provozní potvrzení"] },
  { id: "release", title: "Release Gate", domain: "DEPLOYMENT CONTROL", description: "Kontrolní brána pro vydání změn a bezpečný návrat.", advantage: "Nasazení může být blokováno při chybějících důkazech, selhání testů nebo neověřené obnově.", status: "DESIGN", capabilities: ["Testovací brána", "Kontrola politik", "Schválení vydání", "Rollback evidence"] }
];

const styles = `
.omni-deck{--bg:#07182b;--panel:#0d243c;--line:#244761;--muted:#9db6ca;--ink:#edf6ff;color:var(--ink);background:radial-gradient(ellipse at 82% 0%,#153d60 0,transparent 42%),linear-gradient(145deg,#061426,#0a1e34 65%,#102d49);border:1px solid #244967;border-radius:22px;padding:clamp(16px,2.4vw,28px);margin:24px 0;box-shadow:0 20px 60px #020b1666;font-family:inherit}
.omni-deck *{box-sizing:border-box}.omni-header{display:flex;align-items:flex-start;justify-content:space-between;gap:18px;flex-wrap:wrap}.omni-brand{font-size:10px;letter-spacing:2px;color:#7dc9f7;font-weight:800}.omni-title{font-size:clamp(24px,3vw,36px);font-weight:750;margin:8px 0;color:#f5faff;letter-spacing:-.7px}.omni-subtitle{color:#a9c0d4;font-size:13px;line-height:1.65;max-width:760px}.omni-indicator{border:1px solid #386080;border-radius:99px;padding:8px 12px;color:#b9e2ff;font-size:10px;letter-spacing:1px;white-space:nowrap}
.omni-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:22px 0}.omni-stat{border:1px solid #24445e;background:#0b2138;border-radius:14px;padding:14px}.omni-stat strong{display:block;font-size:25px;color:#f2f8ff}.omni-stat span{font-size:10px;color:#9eb8ce;letter-spacing:.7px}
.omni-tabs{display:flex;gap:7px;flex-wrap:wrap;border-bottom:1px solid #24435d;padding-bottom:14px;margin-bottom:17px}.omni-tabs button,.omni-button{border:1px solid #365a77;background:#102b46;color:#d4e6f4;border-radius:10px;padding:10px 14px;font-size:12px;cursor:pointer}.omni-tabs button[aria-pressed=true]{background:#d7efff;color:#08213a;border-color:#d7efff;font-weight:800}.omni-button.primary{background:#d7efff;color:#09223a;border:0;font-weight:800}.omni-button:disabled{opacity:.5;cursor:not-allowed}
.omni-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:11px}.omni-module{border:1px solid #294b67;background:linear-gradient(155deg,#102a44,#0b2036);border-radius:15px;padding:15px;min-width:0;text-align:left;color:inherit;cursor:pointer;transition:border-color .15s,transform .15s}.omni-module:hover{border-color:#65b8ec;transform:translateY(-1px)}.omni-module[aria-pressed=true]{border-color:#8bd2ff;box-shadow:inset 0 0 0 1px #8bd2ff}.omni-module h3{font-size:15px;margin:10px 0 6px;color:#f1f7fc}.omni-module p{font-size:11px;color:#a9bfd2;line-height:1.55;margin:0 0 12px}.omni-domain{font-size:9px;color:#78c7f7;letter-spacing:1px;font-weight:800}.omni-status{display:inline-flex;border:1px solid #41627c;border-radius:99px;padding:4px 7px;font-size:9px;color:#d4e5f1}.omni-status.live{border-color:#398bd5;background:#102f50;color:#a9d8ff;box-shadow:inset 0 0 0 1px #398bd533}.omni-status.partial{border-color:#8b7041;color:#ffdf9c}.omni-status.design{border-color:#52657a;color:#c2d0dd}
.omni-detail{border:1px solid #2d506d;background:#0c2239;border-radius:16px;padding:18px;margin-top:14px}.omni-detail h3{font-size:19px;margin:7px 0;color:#f2f8ff}.omni-detail p{font-size:12px;color:#a9bfd2;line-height:1.65}.omni-detail ul{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;list-style:none;padding:0;margin:13px 0}.omni-detail li{font-size:11px;color:#d3e2ef;padding:9px 10px;background:#102b45;border:1px solid #254762;border-radius:9px;display:flex;align-items:flex-start;justify-content:space-between;gap:8px}.omni-detail li.done{border-color:#287fc2;background:#0d3152;color:#c5e6ff}.omni-detail li.pending{border-color:#80683e;background:#302a20;color:#f4d99e}.omni-cap-status{font-size:9px;font-weight:800;letter-spacing:.5px;white-space:nowrap;color:#8dccff}.omni-detail li.pending .omni-cap-status{color:#f4d99e}.omni-row{display:flex;justify-content:space-between;gap:12px;border-bottom:1px solid #203e57;padding:10px 0;font-size:12px}.omni-row span{color:#9db6ca}.omni-row strong{color:#edf6ff;text-align:right;overflow-wrap:anywhere}.omni-field{display:block;color:#d6e6f2;font-size:12px;margin:12px 0}.omni-field input,.omni-field textarea,.omni-field select{display:block;width:100%;margin-top:6px;background:#07182a;color:#edf6ff;border:1px solid #365673;border-radius:9px;padding:11px;font:inherit}.omni-contract{border:1px solid #355875;background:#091d31;padding:14px;border-radius:12px;margin-top:13px}.omni-alert{background:#42252b;border:1px solid #84434c;color:#ffdce0;padding:10px;border-radius:10px;font-size:12px;margin:12px 0}.omni-success{background:#12372f;border:1px solid #286453;color:#c9f5e5;padding:10px;border-radius:10px;font-size:12px;margin:12px 0}.omni-note{font-size:10px;color:#819db6;line-height:1.6;margin-top:14px}
.omni-evidence-item{border-bottom:1px solid #203e57;padding:2px 0}.omni-evidence-item summary{cursor:pointer;list-style-position:inside}.omni-evidence-detail{padding:8px 10px 12px}.omni-evidence-json{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;background:#061526;border:1px solid #29465f;border-radius:9px;padding:12px;color:#cfe2f2;font-size:11px;line-height:1.5}
@media(max-width:850px){.omni-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:560px){.omni-grid{grid-template-columns:1fr}.omni-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.omni-detail ul{grid-template-columns:1fr}.omni-deck{border-radius:15px}}
`;

export default function OmniogenControlDeck({ onMissionCreated }: Props) {
  const [tab, setTab] = useState<"overview" | "missions" | "impact" | "evidence" | "workforce" | "integrations">("overview");
  const [selectedModule, setSelectedModule] = useState("mission");
  const [health, setHealth] = useState("checking");
  const [runtimeModules, setRuntimeModules] = useState<Array<{ module_id: string; version: string; state: string }>>([]);
  const [plugins, setPlugins] = useState<Plugin[]>([]);
  const [kernelEvents, setKernelEvents] = useState<KernelEvent[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [missions, setMissions] = useState<MissionContract[]>([]);
  const [receiptCount, setReceiptCount] = useState<number | null>(null);
  const [ledgerValid, setLedgerValid] = useState<boolean | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [purpose, setPurpose] = useState("Bezpečně dokončit úkol bez rozšíření oprávnění.");
  const [maxSteps, setMaxSteps] = useState(8);
  const [maxCostUnits, setMaxCostUnits] = useState(0);
  const [maxImpactUnits, setMaxImpactUnits] = useState(0);
  const [testCostUnits, setTestCostUnits] = useState(0);
  const [testImpactUnits, setTestImpactUnits] = useState(0);
  const [selectedMissionId, setSelectedMissionId] = useState("");
  const [pluginActionDraft, setPluginActionDraft] = useState("calendar.list");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newPluginId, setNewPluginId] = useState("");
  const [newPluginVersion, setNewPluginVersion] = useState("1.0.0");
  const [newPluginDescription, setNewPluginDescription] = useState("");
  const [newPluginPermissions, setNewPluginPermissions] = useState("");
  const [permissionDraft, setPermissionDraft] = useState("");
  const [retryPreviews, setRetryPreviews] = useState<Record<string, ImpactPreviewResult>>({});
  const [retryPreviewBusyId, setRetryPreviewBusyId] = useState("");
  const [taskAttemptViews, setTaskAttemptViews] = useState<Record<string, Array<{ attempt_id: number; attempt_number: number; status: string; started_at: string; finished_at?: string | null; error?: string | null }>>>({});
  const [attemptsBusyId, setAttemptsBusyId] = useState("");

  const refresh = useCallback(async () => {
    setRefreshing(true);
    setError("");
    const results = await Promise.allSettled([api.health(), api.modules(), api.plugins(), api.tasks(), api.missions(), api.executionEvidence(), api.kernelEvents()] as const);
    const [h, m, p, t, ms, ev, ke] = results;
    if (h.status === "fulfilled") setHealth(h.value.status === "ok" ? "online" : "degraded"); else setHealth("offline");
    if (m.status === "fulfilled") setRuntimeModules(m.value.modules); else setRuntimeModules([]);
    if (p.status === "fulfilled") setPlugins(p.value.plugins); else setPlugins([]);
    if (ke.status === "fulfilled") setKernelEvents(ke.value.events.filter((event) => event.name.startsWith("kernel.plugin."))); else setKernelEvents([]);
    if (t.status === "fulfilled") setTasks(t.value.tasks); else setTasks([]);
    if (ms.status === "fulfilled") {
      setMissions(ms.value.missions);
      setSelectedMissionId((current) => current && ms.value.missions.some((x) => x.mission_id === current) ? current : ms.value.missions[0]?.mission_id ?? "");
    }
    if (ev.status === "fulfilled") {
      setReceiptCount(ev.value.verification.checked);
      setLedgerValid(ev.value.verification.valid);
    } else { setReceiptCount(null); setLedgerValid(null); }
    const failed = results.filter((r) => r.status === "rejected").length;
    if (failed) setError(`${failed} datové služby nejsou dostupné. Zobrazené počty se vztahují pouze na úspěšně načtené zdroje.`);
    setRefreshing(false);
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const selected = modules.find((item) => item.id === selectedModule) ?? modules[0];
  const selectedMission = missions.find((item) => item.mission_id === selectedMissionId) ?? null;
  const enabledModules = useMemo(() => runtimeModules.filter((item) => item.state === "enabled").length, [runtimeModules]);
  const activeMissions = missions.filter((item) => item.status === "active").length;
  const succeeded = tasks.filter((item) => item.status === "succeeded").length;
  const queued = tasks.filter((item) => item.status === "queued" || item.status === "running").length;

  async function createMission() {
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await api.createMission({
        module_id: "worldcore.ai-runtime", purpose: purpose.trim(), capabilities: ["ai.execute"],
        forbidden_actions: ["external_write", "financial_transfer", "delete"],
        expires_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
        max_steps: maxSteps, max_cost_units: maxCostUnits, max_impact_units: maxImpactUnits
      });
      setNotice("Kontrakt byl vytvořen a uložen serverem. Kernel ověřil aktivní modul a udělenou schopnost.");
      setSelectedMissionId(created.mission_id);
      await refresh();
      onMissionCreated?.();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření kontraktu selhalo."); }
    finally { setBusy(false); }
  }

  async function authorizeMission() {
    if (!selectedMission) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const capability = selectedMission.capabilities[0];
      if (!capability) throw new Error("Kontrakt neobsahuje žádnou schopnost k ověření.");
      await api.authorizeMission(selectedMission.mission_id, { capability, action: "omniogen.authorization.check", steps: 1, cost_units: testCostUnits, impact_units: testImpactUnits });
      setNotice("Kernel povolil kontrolní akci a odečetl jeden krok z rozpočtu. Tímto se nespustil samostatný AI úkol.");
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Autorizace byla zamítnuta."); await refresh(); }
    finally { setBusy(false); }
  }

  async function revokeMission() {
    if (!selectedMission) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await api.revokeMission(selectedMission.mission_id);
      setNotice("Kontrakt byl odvolán.");
      await refresh();
      onMissionCreated?.();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Odvolání kontraktu selhalo."); }
    finally { setBusy(false); }
  }

  async function retryTask(task: Task) {
    const provider = task.provider.toLowerCase();
    const isLocal = provider === "ollama" || provider === "local" || provider.endsWith("-local");
    if (!isLocal) {
      setError("Externí úloha vyžaduje nové Impact Preview a nové jednorázové schválení před opakováním.");
      return;
    }
    setBusy(true); setError(""); setNotice("");
    try {
      await api.retryTask(task.task_id);
      await api.runTask(task.task_id);
      setNotice("Lokální úloha byla úspěšně opakována pod stejným ID. Server znovu ověřil Mission Contract a rozpočet.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Opakování úlohy selhalo.");
    } finally { setBusy(false); }
  }

  async function loadTaskAttempts(task: Task) {
    setAttemptsBusyId(task.task_id); setError("");
    try {
      const response = await api.taskAttempts(task.task_id);
      setTaskAttemptViews(current => ({ ...current, [task.task_id]: response.attempts }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Historii pokusů se nepodařilo načíst."); }
    finally { setAttemptsBusyId(""); }
  }

  async function createExternalRetryPreview(task: Task) {
    if (!task.mission_contract_id) { setError("Úloha nemá přiřazený Mission Contract."); return; }
    setRetryPreviewBusyId(task.task_id); setError(""); setNotice("");
    try {
      const preview = await api.previewImpact({ mission_id: task.mission_contract_id, action: "ai.task.execute", target: task.provider + ":" + task.model, capability: "ai.execute", estimated_steps: 1, estimated_cost_units: 0, estimated_impact_units: 0, reversibility: "reversible", external_side_effect: true, data_sensitivity: "internal", context: { task_prompt: task.prompt } });
      setRetryPreviews(current => ({ ...current, [task.task_id]: preview }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Nové Impact Preview se nepodařilo vytvořit."); }
    finally { setRetryPreviewBusyId(""); }
  }

  async function decideExternalRetry(task: Task, decision: "approved" | "rejected") {
    const preview = retryPreviews[task.task_id]; if (!preview) return;
    setRetryPreviewBusyId(task.task_id); setError(""); setNotice("");
    try {
      const updated = await api.decideImpactPreview(preview.preview_id, decision);
      setRetryPreviews(current => ({ ...current, [task.task_id]: { ...preview, approval_status: updated.approval_status } }));
      setNotice(decision === "approved" ? "Přesný plán opakování byl schválen." : "Plán opakování byl zamítnut.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Rozhodnutí o opakování selhalo."); }
    finally { setRetryPreviewBusyId(""); }
  }

  async function executeExternalRetry(task: Task) {
    const preview = retryPreviews[task.task_id]; if (!preview || preview.approval_status !== "approved") return;
    setRetryPreviewBusyId(task.task_id); setError(""); setNotice("");
    try {
      await api.retryTask(task.task_id, preview.preview_id);
      const completed = await api.runTask(task.task_id);
      setNotice("Externí úloha byla opakována pod stejným ID: " + completed.status + ". Schválení bylo jednorázové.");
      setRetryPreviews(current => { const next = { ...current }; delete next[task.task_id]; return next; });
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Schválené opakování úlohy selhalo."); await refresh(); }
    finally { setRetryPreviewBusyId(""); }
  }

  async function registerPlugin() {
    const permissions = newPluginPermissions.split(",").map((item) => item.trim()).filter(Boolean);
    setBusy(true); setError(""); setNotice("");
    try {
      await api.registerPlugin({ plugin_id: newPluginId.trim(), version: newPluginVersion.trim(), description: newPluginDescription.trim(), permissions });
      setNotice("Deklarativní plugin byl zaregistrován. Jeho oprávnění zůstávají ve výchozím stavu zakázána.");
      setNewPluginId(""); setNewPluginDescription(""); setNewPluginPermissions("");
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Registrace pluginu selhala."); }
    finally { setBusy(false); }
  }

  async function managePlugin(pluginId: string, operation: "enable" | "disable" | "grant" | "revoke" | "unregister") {
    setBusy(true); setError(""); setNotice("");
    try {
      if (operation === "enable") await api.enablePlugin(pluginId);
      else if (operation === "disable") await api.disablePlugin(pluginId);
      else if (operation === "grant") {
        if (!permissionDraft.trim()) throw new Error("Zadej oprávnění k udělení.");
        await api.grantPluginPermission(pluginId, permissionDraft.trim());
      } else if (operation === "revoke") {
        if (!permissionDraft.trim()) throw new Error("Zadej oprávnění k odebrání.");
        await api.revokePluginPermission(pluginId, permissionDraft.trim());
      } else await api.unregisterPlugin(pluginId);
      setNotice(operation === "unregister" ? "Plugin byl odebrán z katalogu." : "Změna Plugin Control byla uložena.");
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Operace pluginu selhala."); }
    finally { setBusy(false); }
  }

  async function authorizePlugin(pluginId: string) {
    if (!selectedMissionId) { setError("Vyber aktivní Mission Contract."); return; }
    if (!permissionDraft.trim()) { setError("Zadej oprávnění, které má Mission Contract ověřit."); return; }
    if (!pluginActionDraft.trim()) { setError("Zadej přesný název požadované akce."); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await api.authorizePlugin(pluginId, {
        mission_id: selectedMissionId,
        permission: permissionDraft.trim(),
        action: pluginActionDraft.trim(),
        steps: 1,
      });
      setNotice(result.execution_started
        ? "Autorizace proběhla."
        : "OMEGA autorizovala požadavek. Kód pluginu nebyl spuštěn; důkazní záznam byl uložen.");
      await refresh();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Autorizace pluginu byla zamítnuta."); }
    finally { setBusy(false); }
  }

  return <section className="omni-deck" aria-label="OMNIOGEN technical operations control panel">
    <style>{styles}</style>
    <div className="omni-header">
      <div><div className="omni-brand">GLOBALBROKERAI / WORLD CORE X</div><h2 className="omni-title">OMNIOGEN · Technické operační centrum</h2><p className="omni-subtitle">Řídicí vrstva pro autonomní agenty. Každý úkol má omezený záměr, každé oprávnění se kontroluje na serveru a každá podporovaná událost zanechá ověřitelnou stopu.</p></div>
      <span className="omni-indicator">{health === "online" ? "● KERNEL API ONLINE" : health === "degraded" ? "● KERNEL DEGRADED" : health === "offline" ? "● API OFFLINE" : "● CONNECTING"}</span>
    </div>

    <div className="omni-stats">
      <div className="omni-stat"><strong>{runtimeModules.length}</strong><span>MODULY KERNELU</span></div>
      <div className="omni-stat"><strong>{activeMissions}</strong><span>AKTIVNÍ KONTRAKTY</span></div>
      <div className="omni-stat"><strong>{receiptCount ?? "—"}</strong><span>OVĚŘOVANÉ DŮKAZY</span></div>
      <div className="omni-stat"><strong>{plugins.length}</strong><span>REGISTROVANÉ PLUGINY</span></div>
    </div>

    <div className="omni-tabs" role="tablist" aria-label="Sekce OMNIOGEN">
      <button type="button" role="tab" aria-selected={tab === "overview"} aria-pressed={tab === "overview"} onClick={() => setTab("overview")}>Operační přehled</button>
      <button type="button" role="tab" aria-selected={tab === "missions"} aria-pressed={tab === "missions"} onClick={() => setTab("missions")}>Mission Contracts</button>
      <button type="button" role="tab" aria-selected={tab === "impact"} aria-pressed={tab === "impact"} onClick={() => setTab("impact")}>Impact Preview</button>
      <button type="button" role="tab" aria-selected={tab === "evidence"} aria-pressed={tab === "evidence"} onClick={() => setTab("evidence")}>Evidence Ledger</button>
      <button type="button" role="tab" aria-selected={tab === "workforce"} aria-pressed={tab === "workforce"} onClick={() => setTab("workforce")}>AI Workforce</button>
      <button type="button" role="tab" aria-selected={tab === "integrations"} aria-pressed={tab === "integrations"} onClick={() => setTab("integrations")}>Plugin Control</button>
      <button type="button" className="omni-button" disabled={refreshing} onClick={() => void refresh()}>{refreshing ? "Načítám…" : "↻ Obnovit"}</button>
    </div>

    {error && <div className="omni-alert" role="alert">{error}</div>}
    {notice && <div className="omni-success" role="status">{notice}</div>}

    {tab === "overview" && <>
      <div className="omni-grid">
        {modules.map((item) => <button key={item.id} className="omni-module" type="button" aria-pressed={selectedModule === item.id} onClick={() => setSelectedModule(item.id)}>
          <div className="omni-domain">{item.domain}</div><h3>{item.title}</h3><p>{item.description}</p><span className={`omni-status ${item.status.toLowerCase()}`}>{item.status === "LIVE" ? "HOTOVO · IMPLEMENTACE" : item.status === "PARTIAL" ? "ROZPRACOVÁNO" : "PŘIPRAVENÝ NÁVRH"}</span>
        </button>)}
      </div>
      <div className="omni-detail">
        <div className="omni-domain">TECHNICKÁ SPECIFIKACE / {selected.domain}</div><h3>{selected.title}</h3><p>{selected.advantage}</p>
        <div className="omni-note">Legenda: <span style={{color:"#8dccff",fontWeight:800}}>MODRÁ · implementováno</span> &nbsp; <span style={{color:"#f4d99e",fontWeight:800}}>ŽLUTÁ · rozpracováno / neověřeno</span></div><ul>{selected.capabilities.map((capability) => { const done = selected.status === "LIVE" || selected.completedCapabilities?.includes(capability) === true; return <li key={capability} className={done ? "done" : "pending"}><span>{capability}</span><b className="omni-cap-status">{done ? "HOTOVO" : "DALŠÍ FÁZE"}</b></li>; })}</ul>
        <div className="omni-row"><span>Stav implementace</span><strong>{selected.status}</strong></div>
        {selected.id === "mission" && <button className="omni-button primary" type="button" onClick={() => setTab("missions")}>Otevřít správu kontraktů →</button>}
        {selected.id === "evidence" && <button className="omni-button primary" type="button" onClick={() => setTab("evidence")}>Otevřít ověřování důkazů →</button>}
        {selected.id === "impact" && <button className="omni-button primary" type="button" onClick={() => setTab("impact")}>Otevřít Impact Preview →</button>}
        {selected.id === "workforce" && <button className="omni-button primary" type="button" onClick={() => setTab("workforce")}>Otevřít AI Workforce →</button>}
        {selected.id === "plugins" && <button className="omni-button primary" type="button" onClick={() => setTab("integrations")}>Otevřít Plugin Control →</button>}
      </div>
      <div className="omni-detail">
        <div className="omni-domain">PROOF-CARRYING EXECUTION PIPELINE</div><h3>Řetězec kontroly každé akce</h3>
        <ul><li>01 · Mission Contract</li><li>02 · Server Policy Check</li><li>03 · Bounded Execution</li><li>04 · Execution Receipt</li><li>05 · Independent Verification</li><li>06 · Outcome Evaluation</li></ul>
        <p>Aktuálně jsou implementované části kontraktu, předběžné Impact Preview, serverová kontrola před dispatch, limity a hash-chain evidence. Nezávislé hodnocení výsledku a kontrola všech hranic pluginů zůstávají dalšími implementačními kroky.</p>
      </div>
      <div className="omni-row"><span>Kernel modules enabled</span><strong>{enabledModules} / {runtimeModules.length}</strong></div>
      <div className="omni-row"><span>AI úlohy dokončené</span><strong>{succeeded}</strong></div>
      <div className="omni-row"><span>AI úlohy čekající / běžící</span><strong>{queued}</strong></div>
      <div className="omni-row"><span>Integrita evidence</span><strong>{ledgerValid === null ? "NEDOSTUPNÁ" : ledgerValid ? "VALID" : "INTEGRITY ERROR"}</strong></div>
    </>}

    {tab === "missions" && <div className="omni-detail">
      <div className="omni-domain">01 / SERVER-ENFORCED AUTHORITY</div><h3>Mission Contract Control</h3>
      <p>Vytvoř omezený kontrakt pro lokální AI runtime. Před vytvořením server ověří, že vlastnický modul je aktivní a požadovaná schopnost je kernelu udělena.</p>
      <label className="omni-field">Účel úkolu<textarea rows={3} maxLength={4000} value={purpose} onChange={(event) => setPurpose(event.target.value)} /></label>
      <div className="omni-row"><span>Modul / schopnost</span><strong>worldcore.ai-runtime / ai.execute</strong></div>
      <div className="omni-row"><span>Zakázané operace</span><strong>externí zápis · finanční převod · mazání</strong></div>
      <div className="omni-row"><span>Expirace</span><strong>60 minut</strong></div>
      <div className="omni-grid">
        <label className="omni-field">Max. kroky<input type="number" min={1} max={10000} value={maxSteps} onChange={(event) => setMaxSteps(Math.max(1, Math.min(10000, Number(event.target.value) || 1)))} /></label>
        <label className="omni-field">Max. nákladové jednotky<input type="number" min={0} max={1000000} value={maxCostUnits} onChange={(event) => setMaxCostUnits(Math.max(0, Math.min(1000000, Number(event.target.value) || 0)))} /></label>
        <label className="omni-field">Max. jednotky dopadu<input type="number" min={0} max={1000000} value={maxImpactUnits} onChange={(event) => setMaxImpactUnits(Math.max(0, Math.min(1000000, Number(event.target.value) || 0)))} /></label>
      </div>
      <button className="omni-button primary" type="button" disabled={busy || !purpose.trim()} onClick={() => void createMission()}>{busy ? "Provádím…" : "Vytvořit serverový kontrakt"}</button>
      <div className="omni-contract">
        <label className="omni-field">Uložené kontrakty<select value={selectedMissionId} onChange={(event) => setSelectedMissionId(event.target.value)}><option value="">Vyber kontrakt</option>{missions.map((item) => <option key={item.mission_id} value={item.mission_id}>{item.status.toUpperCase()} · {item.purpose.slice(0, 60)}</option>)}</select></label>
        {selectedMission ? <>
          <div className="omni-row"><span>Stav</span><strong>{selectedMission.status.toUpperCase()}</strong></div>
          <div className="omni-row"><span>Spotřebované kroky</span><strong>{selectedMission.used_steps} / {selectedMission.max_steps}</strong></div>
          <div className="omni-row"><span>Nákladové jednotky</span><strong>{selectedMission.used_cost_units} / {selectedMission.max_cost_units}</strong></div>
          <div className="omni-row"><span>Jednotky dopadu</span><strong>{selectedMission.used_impact_units} / {selectedMission.max_impact_units}</strong></div>
          <div className="omni-row"><span>Kontrakt ID</span><strong>{selectedMission.mission_id}</strong></div>
          <div className="omni-grid">
            <label className="omni-field">Testovací nákladové jednotky<input type="number" min={0} max={1000000} value={testCostUnits} onChange={(event) => setTestCostUnits(Math.max(0, Math.min(1000000, Number(event.target.value) || 0)))} /></label>
            <label className="omni-field">Testovací jednotky dopadu<input type="number" min={0} max={1000000} value={testImpactUnits} onChange={(event) => setTestImpactUnits(Math.max(0, Math.min(1000000, Number(event.target.value) || 0)))} /></label>
          </div>
          <button className="omni-button primary" type="button" disabled={busy || selectedMission.status !== "active"} onClick={() => void authorizeMission()}>Otestovat serverové povolení a rozpočet</button>
          <button className="omni-button" type="button" disabled={busy || selectedMission.status !== "active"} onClick={() => void revokeMission()}>Odvolat kontrakt</button>
        </> : <p>Vyber existující kontrakt nebo vytvoř nový.</p>}
      </div>
      <p className="omni-note">Test povolení ověřuje kontrakt a spotřebuje krok. Nespouští skutečný AI task. AI úloha se spouští samostatně přes orchestrátor.</p>
    </div>}

    {tab === "impact" && <OmniogenImpactPreview missions={missions} selectedMissionId={selectedMissionId} onMissionChange={setSelectedMissionId} />}

    {tab === "evidence" && <OmniogenEvidenceLedger />}

    {tab === "workforce" && <div className="omni-detail">
      <div className="omni-domain">AGENT EXECUTION / TASK RUNTIME</div><h3>AI Workforce · přehled běhu</h3>
      <div className="omni-row"><span>Celkem úloh</span><strong>{tasks.length}</strong></div>
      <div className="omni-row"><span>Dokončené úlohy</span><strong>{succeeded}</strong></div>
      <div className="omni-row"><span>Čekající / běžící</span><strong>{queued}</strong></div>
      <div className="omni-row"><span>Selhané úlohy</span><strong>{tasks.filter((item) => item.status === "failed").length}</strong></div>
      <div className="omni-contract">{tasks.slice(0, 12).map((task) => <div className="omni-evidence-item" key={task.task_id}>
        <div className="omni-row"><span>{task.prompt.slice(0, 72)}<br />{task.provider} · {task.model}<br /><small>ID {task.task_id} · pokusy {task.attempt_count ?? 0}</small></span><strong>{task.status.toUpperCase()}</strong></div>
        <button className="omni-button" type="button" disabled={attemptsBusyId === task.task_id} onClick={() => void loadTaskAttempts(task)}>{attemptsBusyId === task.task_id ? "Načítám historii…" : "Zobrazit historii pokusů"}</button>
        {taskAttemptViews[task.task_id] && <div className="omni-contract"><strong>Historie spuštění</strong>{taskAttemptViews[task.task_id].length === 0 ? <p className="omni-note">Zatím nebyl zaznamenán žádný pokus.</p> : taskAttemptViews[task.task_id].map(attempt => <div className="omni-row" key={attempt.attempt_id}><span>Pokus {attempt.attempt_number}<br />{new Date(attempt.started_at).toLocaleString()} {attempt.finished_at ? "→ " + new Date(attempt.finished_at).toLocaleString() : ""}{attempt.error ? <><br />{attempt.error}</> : ""}</span><strong>{attempt.status.toUpperCase()}</strong></div>)}</div>}
        {task.status === "failed" && (() => {
          const provider = task.provider.toLowerCase();
          const isLocal = provider === "ollama" || provider === "local" || provider.endsWith("-local");
          const preview = retryPreviews[task.task_id];
          const previewBusy = retryPreviewBusyId === task.task_id;
          return <div className="omni-contract">
            {isLocal ? <button className="omni-button" type="button" disabled={busy || previewBusy} onClick={() => void retryTask(task)}>↻ Opakovat lokální úlohu</button> : <>
              {!preview && <button className="omni-button" type="button" disabled={busy || previewBusy || !task.mission_contract_id} onClick={() => void createExternalRetryPreview(task)}>{previewBusy ? "Vyhodnocuji…" : "Vytvořit nové Impact Preview"}</button>}
              {preview && <><div className="omni-row"><span>Nové posouzení</span><strong>{preview.decision.toUpperCase()} · {preview.risk.toUpperCase()}</strong></div>
                <div className="omni-row"><span>Schválení</span><strong>{preview.approval_status.toUpperCase()}</strong></div>
                <div className="omni-row"><span>Platnost</span><strong>{new Date(preview.expires_at).toLocaleString()}</strong></div>
                {preview.approval_status === "pending" && <div className="omni-tabs"><button className="omni-button primary" type="button" disabled={previewBusy} onClick={() => void decideExternalRetry(task, "approved")}>Schválit opakování</button><button className="omni-button" type="button" disabled={previewBusy} onClick={() => void decideExternalRetry(task, "rejected")}>Zamítnout</button></div>}
                {preview.approval_status === "approved" && <button className="omni-button primary" type="button" disabled={previewBusy || busy} onClick={() => void executeExternalRetry(task)}>Spustit jednorázové opakování</button>}
                {preview.reasons.length > 0 && <p className="omni-note">Blokace: {preview.reasons.join(", ")}</p>}
                <button className="omni-button" type="button" disabled={previewBusy} onClick={() => setRetryPreviews(current => { const next = { ...current }; delete next[task.task_id]; return next; })}>Zahodit posouzení</button></>}
            </>}</div>;
        })()}
      </div>)}{tasks.length === 0 && <p>Zatím nejsou dostupné žádné úlohy.</p>}</div>
      <p className="omni-note">Tato obrazovka zobrazuje skutečné tasky z API. Centrální delegování více agentů a zděděné scope kontraktů zatím nejsou dokončené.</p>
    </div>}

    {tab === "integrations" && <div className="omni-detail">
      <div className="omni-domain">TOOL ACCESS / PLUGIN GOVERNANCE</div><h3>Plugin Control Plane</h3>
      <p>Správa deklarativního katalogu pluginů. Registrace nevykonává cizí kód a všechna nová oprávnění začínají jako zakázaná.</p>
      <div className="omni-contract">
        <h3>Registrovat plugin</h3>
        <label className="omni-field">Identifikátor<input value={newPluginId} onChange={(event) => setNewPluginId(event.target.value)} placeholder="např. calendar.connector" maxLength={100} /></label>
        <label className="omni-field">Verze<input value={newPluginVersion} onChange={(event) => setNewPluginVersion(event.target.value)} placeholder="1.0.0" maxLength={100} /></label>
        <label className="omni-field">Popis<input value={newPluginDescription} onChange={(event) => setNewPluginDescription(event.target.value)} maxLength={500} /></label>
        <label className="omni-field">Deklarovaná oprávnění (oddělená čárkou)<input value={newPluginPermissions} onChange={(event) => setNewPluginPermissions(event.target.value)} placeholder="calendar.read, calendar.write" /></label>
        <button className="omni-button primary" type="button" disabled={busy || !newPluginId.trim() || !newPluginVersion.trim()} onClick={() => void registerPlugin()}>Zaregistrovat plugin</button>
      </div>
      <div className="omni-contract">
        <h3>Historie změn pluginů</h3>
        <p>Trvalý časový záznam registrace, změn stavu a oprávnění v kernel event logu.</p>
        {kernelEvents.length === 0 ? <p className="omni-note">Zatím nejsou zaznamenané změny pluginů.</p> : kernelEvents.slice(0, 20).map((event) => <div className="omni-row" key={event.event_id}>
          <span>{event.name.replace("kernel.plugin.", "").replaceAll(".", " · ")}<br /><small>{String(event.payload.plugin_id ?? "plugin")} {event.payload.permission ? "· " + String(event.payload.permission) : ""}<br />{new Date(event.occurred_at).toLocaleString()}</small></span>
          <strong>ZAZNAMENÁNO</strong>
        </div>)}
      </div>
      {plugins.map((plugin) => <div className="omni-contract" key={plugin.plugin_id}>
        <div className="omni-row"><span>{plugin.plugin_id} · {plugin.version}</span><strong>{plugin.state.toUpperCase()}</strong></div>
        <p>{plugin.description}</p>
        <div className="omni-row"><span>Požadovaná oprávnění</span><strong>{plugin.permissions.join(", ") || "Žádná"}</strong></div>
        <div className="omni-row"><span>Udělená oprávnění</span><strong>{plugin.granted_permissions.join(", ") || "Žádná"}</strong></div>
        <div className="omni-row"><span>Oprávnění k úpravě</span><strong>{permissionDraft || "Zadej níže"}</strong></div>
        <label className="omni-field">Oprávnění<input value={permissionDraft} onChange={(event) => setPermissionDraft(event.target.value)} placeholder="např. calendar.read" /></label>
        <div className="omni-tabs">
          <button className="omni-button primary" type="button" disabled={busy || plugin.state === "enabled"} onClick={() => void managePlugin(plugin.plugin_id, "enable")}>Zapnout</button>
          <button className="omni-button" type="button" disabled={busy || plugin.state !== "enabled"} onClick={() => void managePlugin(plugin.plugin_id, "disable")}>Vypnout</button>
          <button className="omni-button" type="button" disabled={busy || !permissionDraft.trim()} onClick={() => void managePlugin(plugin.plugin_id, "grant")}>Udělit oprávnění</button>
          <button className="omni-button" type="button" disabled={busy || !permissionDraft.trim()} onClick={() => void managePlugin(plugin.plugin_id, "revoke")}>Odebrat oprávnění</button>
          <button className="omni-button" type="button" disabled={busy} onClick={() => void managePlugin(plugin.plugin_id, "unregister")}>Odregistrovat</button>
        </div>
        <div className="omni-contract">
          <h3>OMEGA · ověřit požadavek</h3>
          <label className="omni-field">Mission Contract
            <select value={selectedMissionId} onChange={(event) => setSelectedMissionId(event.target.value)}>
              <option value="">Vyber kontrakt</option>
              {missions.filter((mission) => mission.module_id === plugin.plugin_id && mission.status === "active").map((mission) =>
                <option key={mission.mission_id} value={mission.mission_id}>{mission.purpose.slice(0, 90)} · {mission.mission_id.slice(0, 8)}</option>
              )}
            </select>
          </label>
          <label className="omni-field">Požadovaná akce
            <input value={pluginActionDraft} onChange={(event) => setPluginActionDraft(event.target.value)} placeholder="calendar.list" maxLength={200} />
          </label>
          <button className="omni-button primary" type="button" disabled={busy || plugin.state !== "enabled" || !selectedMissionId || !permissionDraft.trim() || !pluginActionDraft.trim()} onClick={() => void authorizePlugin(plugin.plugin_id)}>Ověřit oprávnění přes OMEGA</button>
          <p className="omni-note">Ověří stav pluginu, manifest, udělené oprávnění, vlastníka Mission Contractu a jeho limity. Úspěch znamená pouze autorizaci; spuštění externího kódu se zde neprovádí.</p>
        </div>
      </div>)}
      {plugins.length === 0 && <p>API nevrátilo žádné registrované pluginy.</p>}
      <p className="omni-note">PluginEngine spravuje metadata a oprávnění. Každý požadavek nyní prochází serverovou OMEGA autorizací a Mission Contractem; izolovaný externí executor zůstává další fází.</p>
    </div>}
  </section>;
}
