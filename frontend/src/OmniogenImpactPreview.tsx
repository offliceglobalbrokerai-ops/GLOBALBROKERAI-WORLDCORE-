import { useEffect, useState } from "react";
import { api, type ImpactPreviewHistoryRecord, type ImpactPreviewResult, type MissionContract } from "./api";

type Props = { missions: MissionContract[]; selectedMissionId: string; onMissionChange: (id: string) => void };

const impactLabels: Record<string, string> = {
  mission_not_found_or_out_of_scope: "Kontrakt nebyl nalezen nebo je mimo rozsah.",
  mission_not_active: "Kontrakt není aktivní.",
  mission_expired: "Kontrakt vypršel.",
  mission_expiry_invalid: "Kontrakt má neplatnou expiraci.",
  capability_not_in_mission: "Požadovaná schopnost není v kontraktu.",
  action_capability_mismatch: "Schopnost neodpovídá typu akce.",
  action_not_supported_by_generic_preview: "Tento typ akce nemá podporovaný adaptér.",
  provider_not_available: "Poskytovatel není registrován v AI runtime.",
  context_key_limit_exceeded: "Doplňující kontext překračuje limit 30 položek.",
  action_explicitly_forbidden: "Akce je v kontraktu výslovně zakázána.",
  step_budget_exceeded: "Překročen limit kroků.",
  cost_budget_exceeded: "Překročen nákladový limit.",
  impact_budget_exceeded: "Překročen limit dopadu.",
  critical_action_requires_separate_specialized_workflow: "Kritická akce vyžaduje samostatný specializovaný postup.",
  irreversible_action: "Nevratná akce.",
  partially_reversible_action: "Částečně vratná akce.",
  external_side_effect: "Vedlejší účinek mimo WORLDCORE.",
  confidential_data: "Práce s důvěrnými daty.",
  restricted_data: "Práce s omezenými daty.",
  high_estimated_impact: "Vysoký odhadovaný dopad.",
  high_estimated_cost: "Vysoký odhadovaný náklad.",
  dependency_cycle_detected: "Graf obsahuje cyklické vazby; pořadí dopadu není jednoznačné.",
  dependency_graph_contains_cycle: "Graf obsahuje cyklické vazby.",
  dependency_graph_not_supplied: "Nebyl zadán dependency graph.",
  dependency_graph_target_missing: "Cílový uzel nebyl v dodaném grafu nalezen; posouzení je blokováno.",
  critical_dependency_affected: "Změna zasahuje kritické navazující systémy.",
  wide_dependency_blast_radius: "Změna má široký rozsah navazujících dopadů.",
  target_not_found_in_dependency_graph: "Cílový uzel nebyl v grafu jednoznačně nalezen.",
};

function impactLabel(code: string): string {
  return impactLabels[code] ?? code.replace(/_/g, " ");
}

export default function OmniogenImpactPreview({ missions, selectedMissionId, onMissionChange }: Props) {
  const [action, setAction] = useState("ai.task.execute");
  const [target, setTarget] = useState("workspace/project");
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("small");
  const [taskPrompt, setTaskPrompt] = useState("");
  const [dependencyGraphJson, setDependencyGraphJson] = useState("");
  const [taskBusy, setTaskBusy] = useState(false);
  const [taskStarted, setTaskStarted] = useState(false);
  const [queuedTaskId, setQueuedTaskId] = useState("");
  const [taskOutcome, setTaskOutcome] = useState("");
  const [capability, setCapability] = useState("ai.execute");
  const [steps, setSteps] = useState(1);
  const [cost, setCost] = useState(0);
  const [impact, setImpact] = useState(0);
  const [reversibility, setReversibility] = useState<"reversible" | "partially_reversible" | "irreversible">("reversible");
  const [external, setExternal] = useState(false);
  const [sensitivity, setSensitivity] = useState<"public" | "internal" | "confidential" | "restricted">("internal");
  const [result, setResult] = useState<ImpactPreviewResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [error, setError] = useState("");
  const [history, setHistory] = useState<ImpactPreviewHistoryRecord[]>([]);
  const [selectedHistory, setSelectedHistory] = useState<ImpactPreviewHistoryRecord | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const [historyError, setHistoryError] = useState("");

  async function refreshHistory() {
    setHistoryBusy(true); setHistoryError("");
    try { setHistory((await api.impactPreviewHistory(50)).previews); }
    catch (reason) { setHistoryError(reason instanceof Error ? reason.message : "Historii se nepodařilo načíst."); }
    finally { setHistoryBusy(false); }
  }

  async function openHistoryItem(previewId: string) {
    setHistoryError("");
    try { setSelectedHistory(await api.getImpactPreviewHistoryItem(previewId)); }
    catch (reason) { setHistoryError(reason instanceof Error ? reason.message : "Detail se nepodařilo načíst."); }
  }

  useEffect(() => { void refreshHistory(); }, []);

  const isAiTask = action.trim() === "ai.task.execute";
  const providerHasExternalEffect = !["ollama", "local"].includes(provider.trim().toLowerCase()) && !provider.trim().toLowerCase().endsWith("-local");
  const effectiveTarget = isAiTask ? provider.trim() + ":" + model.trim() : target.trim();
  const effectiveCapability = isAiTask ? "ai.execute" : capability.trim();
  const effectiveExternal = isAiTask ? providerHasExternalEffect : external;

  async function preview() {
    if (!selectedMissionId) { setError("Nejprve vyber aktivní Mission Contract."); return; }
    setBusy(true); setError(""); setResult(null); setTaskOutcome(""); setTaskStarted(false); setQueuedTaskId("");
    let dependencyGraph: unknown;
    if (dependencyGraphJson.trim()) {
      try { dependencyGraph = JSON.parse(dependencyGraphJson); }
      catch { setError("Dependency Graph musí být platný JSON objekt."); setBusy(false); return; }
    }
    try {
      setResult(await api.previewImpact({
        mission_id: selectedMissionId, action: action.trim(), target: effectiveTarget, capability: effectiveCapability,
        estimated_steps: isAiTask ? 1 : steps,
        estimated_cost_units: isAiTask ? 0 : cost,
        estimated_impact_units: isAiTask ? 0 : impact,
        reversibility: isAiTask ? "reversible" : reversibility,
        external_side_effect: effectiveExternal,
        data_sensitivity: isAiTask ? "internal" : sensitivity,
        context: { ...(isAiTask ? { task_prompt: taskPrompt } : {}), ...(dependencyGraph ? { dependency_graph: dependencyGraph } : {}) }
      }));
      void refreshHistory();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Impact Preview se nepodařilo vyhodnotit."); }
    finally { setBusy(false); }
  }

  async function decide(decision: "approved" | "rejected") {
    if (!result?.preview_id) return;
    setDecisionBusy(true); setError("");
    try {
      const updated = await api.decideImpactPreview(result.preview_id, decision);
      setResult(current => current ? { ...current, approval_status: updated.approval_status, decided_by: updated.decided_by } : current);
      void refreshHistory();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Rozhodnutí se nepodařilo uložit."); }
    finally { setDecisionBusy(false); }
  }

  async function executeApprovedTask() {
    if (!result || !selectedMissionId || !isAiTask || !taskPrompt.trim()) return;
    if (result.decision !== "allow" && !(result.decision === "approval_required" && result.approval_status === "approved")) return;
    setTaskBusy(true); setTaskStarted(true); setError(""); setTaskOutcome("");
    // Keep the ID in this invocation as well as React state: state updates are asynchronous.
    let taskId = queuedTaskId;
    try {
      if (!taskId) {
        const task = await api.createTask({
          prompt: taskPrompt.trim(), provider: provider.trim(), model: model.trim(),
          mission_contract_id: selectedMissionId,
          ...(result.approval_status === "approved" ? { impact_approval_id: result.preview_id } : {}),
        });
        taskId = task.task_id;
        setQueuedTaskId(taskId);
        setTaskOutcome("Úloha " + taskId + " byla zařazena; čeká na výsledek.");
      }
      const completed = await api.runTask(taskId);
      setTaskStarted(true);
      setTaskOutcome("Úloha " + completed.task_id + ": " + completed.status + (completed.result ? " — " + completed.result : ""));
    } catch (reason) {
      if (taskId) {
        // Persist the ID even when createTask succeeded before a later request failed.
        setQueuedTaskId(taskId);
        try {
          const recovered = await api.getTask(taskId);
          if (recovered.status !== "queued") {
            setTaskStarted(true);
            setTaskOutcome(
              "Stav úlohy " + recovered.task_id + ": " + recovered.status
              + (recovered.result ? " — " + recovered.result : "")
              + (recovered.error ? " — " + recovered.error : "")
              + ". Stav byl obnoven ze serveru."
            );
            setError("");
            return;
          }
        } catch {
          // Keep the original error; a later retry will reuse the same task ID.
        }
      }
      setTaskStarted(false);
      setError(reason instanceof Error ? reason.message : "Spuštění úlohy se nezdařilo.");
    } finally { setTaskBusy(false); void refreshHistory(); }
  }

  return <div className="omni-detail">
    <div className="omni-domain">02 / PRE-ACTION CONSEQUENCE REVIEW</div>
    <h3>Impact Preview · analýza před akcí</h3>
    <p>Server vyhodnotí navrženou akci proti aktivnímu kontraktu, oprávněním a zbývajícím rozpočtům. Náhled nic nespouští a nespotřebovává rozpočet.</p>
    <section className="omni-contract" aria-label="Historie Impact Preview">
      <div className="omni-row"><strong>Historie posouzení</strong><button className="omni-button" type="button" disabled={historyBusy} onClick={() => void refreshHistory()}>{historyBusy ? "Načítám…" : "Obnovit historii"}</button></div>
      {historyError && <div className="omni-alert" role="alert">{historyError}</div>}
      {history.length === 0 && !historyBusy && <p className="omni-note">Zatím nejsou uložena žádná posouzení.</p>}
      {history.map(item => <button key={item.preview_id} className="omni-row" type="button" onClick={() => void openHistoryItem(item.preview_id)} style={{ width: "100%", textAlign: "left", cursor: "pointer" }}>
        <span>{new Date(item.created_at).toLocaleString()} · {item.mission_id.slice(0, 12)}</span>
        <strong>{item.approval_status.toUpperCase()} · {item.decision.toUpperCase()}</strong>
      </button>)}
      {selectedHistory && <div className="omni-contract">
        <h4>Detail uloženého posouzení</h4>
        <div className="omni-row"><span>ID</span><strong>{selectedHistory.preview_id}</strong></div>
        <div className="omni-row"><span>Mission Contract</span><strong>{selectedHistory.mission_id}</strong></div>
        <div className="omni-row"><span>Stav</span><strong>{selectedHistory.approval_status.toUpperCase()}</strong></div>
        <div className="omni-row"><span>Vyžádal</span><strong>{selectedHistory.requested_by}</strong></div>
        <div className="omni-row"><span>Rozhodl</span><strong>{selectedHistory.decided_by ?? "—"}</strong></div>
        <div className="omni-row"><span>Vytvořeno</span><strong>{new Date(selectedHistory.created_at).toLocaleString()}</strong></div>
        <div className="omni-row"><span>Platnost do</span><strong>{new Date(selectedHistory.expires_at).toLocaleString()}</strong></div>
        <div className="omni-row"><span>SHA-256</span><strong>{selectedHistory.plan_hash}</strong></div>
        <p className="omni-note">Historie obsahuje pouze metadata; citlivý obsah zadání ani původní plán se nevydává.</p>
      </div>}
    </section>
    <label className="omni-field">Mission Contract<select value={selectedMissionId} onChange={event => { onMissionChange(event.target.value); setResult(null); }}>
      <option value="">Vyber kontrakt</option>{missions.map(m => <option key={m.mission_id} value={m.mission_id}>{m.status.toUpperCase()} · {m.purpose.slice(0, 55)}</option>)}
    </select></label>
    <div className="omni-grid">
      <label className="omni-field">Typ akce<input value={action} onChange={event => { setAction(event.target.value); setResult(null); }} maxLength={200} /></label>
      {isAiTask ? <>
        <label className="omni-field">AI poskytovatel<input value={provider} onChange={event => { setProvider(event.target.value); setResult(null); }} maxLength={100} /></label>
        <label className="omni-field">Model<input value={model} onChange={event => { setModel(event.target.value); setResult(null); }} maxLength={200} /></label>
      </> : <label className="omni-field">Cílový zdroj<input value={target} onChange={event => { setTarget(event.target.value); setResult(null); }} maxLength={500} /></label>}
      <label className="omni-field">Požadovaná schopnost<input value={isAiTask ? "ai.execute" : capability} disabled={isAiTask} onChange={event => { setCapability(event.target.value); setResult(null); }} maxLength={128} /></label>
      <label className="omni-field">Odhad kroků<input type="number" min={1} max={1000} value={steps} disabled={isAiTask} onChange={event => { setSteps(Math.max(1, Math.min(1000, Number(event.target.value) || 1))); setResult(null); }} /></label>
      <label className="omni-field">Odhad nákladů<input type="number" min={0} max={1000000} value={cost} disabled={isAiTask} onChange={event => { setCost(Math.max(0, Math.min(1000000, Number(event.target.value) || 0))); setResult(null); }} /></label>
      <label className="omni-field">Odhad dopadu<input type="number" min={0} max={1000000} value={impact} disabled={isAiTask} onChange={event => { setImpact(Math.max(0, Math.min(1000000, Number(event.target.value) || 0))); setResult(null); }} /></label>
      <label className="omni-field">Vratnost<select value={reversibility} disabled={isAiTask} onChange={event => { setReversibility(event.target.value as typeof reversibility); setResult(null); }}>
        <option value="reversible">Vratná</option><option value="partially_reversible">Částečně vratná</option><option value="irreversible">Nevratná</option>
      </select></label>
      <label className="omni-field">Citlivost dat<select value={sensitivity} disabled={isAiTask} onChange={event => { setSensitivity(event.target.value as typeof sensitivity); setResult(null); }}>
        <option value="public">Veřejná</option><option value="internal">Interní</option><option value="confidential">Důvěrná</option><option value="restricted">Omezená</option>
      </select></label>
    </div>
    {isAiTask
      ? <div className="omni-note">Cíl: {effectiveTarget}. Externí účinek: {effectiveExternal ? "ano" : "ne"} (odvozeno z poskytovatele).</div>
      : <label className="omni-field"><input style={{ width: "auto", display: "inline-block" }} type="checkbox" checked={external} onChange={event => { setExternal(event.target.checked); setResult(null); }} /> Akce má vedlejší účinek mimo WORLDCORE</label>}
    {isAiTask && <label className="omni-field">Přesné zadání AI úlohy<textarea value={taskPrompt} onChange={event => { setTaskPrompt(event.target.value); setResult(null); }} rows={3} maxLength={60000} placeholder="Zadání, které bude následně předáno schválenému AI poskytovateli… (limit 60 000 znaků; UTF-8 limit ověřuje server)" /></label>}
    <label className="omni-field">Dependency Graph · JSON vazby dopadu
      <textarea value={dependencyGraphJson} onChange={event => { setDependencyGraphJson(event.target.value); setResult(null); }} rows={6} maxLength={30000} placeholder={'{"nodes":[{"id":"api","label":"API","kind":"module","criticality":"high"},{"id":"db","label":"Databáze","kind":"data","criticality":"critical"},{"id":"ui","label":"Uživatelský panel","kind":"service","criticality":"medium"}],"edges":[{"source":"api","target":"ui","relation":"calls"},{"source":"api","target":"db","relation":"writes"}]}'}/>
    </label>
    <p className="omni-note">Hrana source → target znamená směr možného dopadu. Nejvýše 100 uzlů a 300 vazeb. Graf je vstupní mapa, nikoli automaticky ověřený inventář běžících služeb.</p>
    <button className="omni-button primary" type="button" disabled={busy || !selectedMissionId || !action.trim() || !(isAiTask ? provider.trim() && model.trim() && taskPrompt.trim() : target.trim()) || !effectiveCapability} onClick={() => void preview()}>{busy ? "Vyhodnocuji…" : "Vyhodnotit dopady před akcí"}</button>
    {error && <div className="omni-alert" role="alert">{error}</div>}
    {result && <div className="omni-contract" aria-live="polite">
      <div className="omni-row"><span>Rozhodnutí</span><strong>{result.decision === "allow" ? "POVOLENO – NÍZKÉ RIZIKO" : result.decision === "approval_required" && result.approval_status === "approved" ? "SCHVÁLENO – PŘIPRAVENO KE SPUŠTĚNÍ" : result.decision === "approval_required" && result.approval_status === "rejected" ? "SCHVÁLENÍ ZAMÍTNUTO" : result.decision === "approval_required" ? "VYŽADUJE SCHVÁLENÍ" : "BLOKOVÁNO"}</strong></div>
      <div className="omni-row"><span>Klasifikace rizika</span><strong>{result.risk.toUpperCase()} · {result.risk_points} bodů</strong></div>
      <div className="omni-row"><span>Pravidlo schválení</span><strong>{result.approval_policy.medium_risk_or_higher_requires_human_approval ? "STŘEDNÍ A VYŠŠÍ RIZIKO VYŽADUJE ČLOVĚKA" : "DLE POLITIKY"}</strong></div>
      <div className="omni-row"><span>Platnost schválení</span><strong>{result.approval_policy.approval_window_minutes} minut · přesný hash plánu</strong></div>
      {result.dependency_graph && <div className="omni-contract">
        <h4>Dependency Graph · analýza závislostí</h4>
        <div className="omni-row"><span>Stav grafu</span><strong>{result.dependency_graph.status.toUpperCase()}</strong></div>
        {result.dependency_graph.status === "analyzed" && <>
          <div className="omni-row"><span>Změněný uzel</span><strong>{result.dependency_graph.changed_node}</strong></div>
          <div className="omni-row"><span>Navazující dopady</span><strong>{result.dependency_graph.downstream.length}</strong></div>
          <div className="omni-row"><span>Předpoklady / upstream</span><strong>{result.dependency_graph.upstream.length}</strong></div>
          <div className="omni-row"><span>Dotčené kritické uzly</span><strong>{result.dependency_graph.critical_path.length}</strong></div>
          <div className="omni-note">Řetězec dopadu: {result.dependency_graph.affected_nodes.map(id => result.dependency_graph.nodes.find(node => node.id === id)?.label ?? id).join(" → ")}</div>
          {result.dependency_graph.critical_path.map(id => <div className="omni-row" key={id}><span>Kritická závislost</span><strong>{result.dependency_graph.nodes.find(node => node.id === id)?.label ?? id}</strong></div>)}
          <h4>Vazby v grafu</h4>
          {result.dependency_graph.edges.map((edge, index) => <div className="omni-row" key={index}>
            <span>{result.dependency_graph.nodes.find(node => node.id === edge.source)?.label ?? edge.source} → {result.dependency_graph.nodes.find(node => node.id === edge.target)?.label ?? edge.target}</span>
            <strong>{edge.relation}</strong>
          </div>)}
        </>}
        {result.dependency_graph.warnings.map(warning => <div className="omni-alert" key={warning}>{impactLabel(warning)}</div>)}
      </div>}
      {result.budget_snapshot && <div className="omni-contract">
        <h4>Rozpočet Mission Contractu · před akcí</h4>
        {(["steps", "cost", "impact"] as const).map((key) => {
          const item = result.budget_snapshot?.[key];
          if (!item) return null;
          const label = key === "steps" ? "Kroky" : key === "cost" ? "Náklady" : "Dopad";
          const fits = item.requested <= item.remaining;
          return <div className="omni-row" key={key}><span>{label} · zbývá {item.remaining} / {item.maximum}</span><strong>{item.used} využito · požadavek {item.requested} {fits ? "· V LIMITU" : "· PŘEKROČENO"}</strong></div>;
        })}
        <p className="omni-note">Náhled je pouze kontrolní snímek. Rozpočet se odečte až při skutečné autorizaci/spuštění na serveru.</p>
      </div>}
      {result.risk_factors.length > 0 && <><h4>Faktory rizika</h4><ul>{result.risk_factors.map(factor => <li key={factor}>{impactLabel(factor)}</li>)}</ul></>}
      <div className="omni-row"><span>Model vyhodnocení</span><strong>{result.model}</strong></div>
      <div className="omni-row"><span>Stav schválení</span><strong>{result.approval_status.toUpperCase()}</strong></div>
      <div className="omni-row"><span>Vyžádal</span><strong>{result.requested_by}</strong></div>
      {result.decided_by && <div className="omni-row"><span>Schválil / zamítl</span><strong>{result.decided_by}</strong></div>}
      <div className="omni-row"><span>ID předběžného posouzení</span><strong>{result.preview_id}</strong></div>
      <div className="omni-row"><span>Platnost do</span><strong>{new Date(result.expires_at).toLocaleString()}</strong></div>
      <div className="omni-row"><span>SHA-256 plánu</span><strong>{result.plan_hash.slice(0, 20)}…</strong></div>
      {result.approval_status === "pending" && <div className="omni-tabs">
        <button className="omni-button primary" type="button" disabled={decisionBusy} onClick={() => void decide("approved")}>Schválit přesně tento plán</button>
        <button className="omni-button" type="button" disabled={decisionBusy} onClick={() => void decide("rejected")}>Zamítnout plán</button>
      </div>}
      {result.reasons.length > 0 && <><h4>Důvody</h4><ul>{result.reasons.map(reason => <li key={reason}>{impactLabel(reason)}</li>)}</ul></>}
      <h4>Opatření</h4><ul>{result.mitigations.map(item => <li key={item}>{item}</li>)}</ul>
      <div className="omni-row"><span>Rozpočet spotřebován</span><strong>{result.budget_consumed ? "ANO" : "NE"}</strong></div>
      <div className="omni-row"><span>Akce spuštěna</span><strong>{result.execution_started ? "ANO" : "NE"}</strong></div>
      {isAiTask && (result.decision === "allow" || (result.decision === "approval_required" && result.approval_status === "approved")) && <>
        <h4>Spuštění schválené AI úlohy</h4>
        <button className="omni-button primary" type="button" disabled={taskBusy || taskStarted || !taskPrompt.trim()} onClick={() => void executeApprovedTask()}>{taskBusy ? "Spouštím…" : "Vytvořit a spustit úlohu podle tohoto posouzení"}</button>
        {taskOutcome && <div className="omni-alert" role="status">{taskOutcome}</div>}
      </>}
      <p className="omni-note">Výsledek je deterministické předběžné posouzení z deklarovaných údajů; není to simulace skutečného dependency graphu ani záruka bezpečnosti. AI runtime nyní odhaduje 1 krok, 0 nákladových a 0 dopadových jednotek; skutečná spotřeba tokenů a dopad se zatím neměří. AI prompt je svázán SHA-256 hashem a jeho text se do preview evidence neukládá. Schválení platí 15 minut pouze pro tento přesný plán a lze ho spotřebovat jednou. Jakákoli změna plánu vyžaduje nové posouzení. Samotné schválení není spuštění.</p>
    </div>}
  </div>;
}
