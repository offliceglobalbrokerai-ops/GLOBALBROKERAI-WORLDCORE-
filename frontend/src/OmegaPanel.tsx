import { useCallback, useEffect, useState } from "react";
import { api, type OmegaBrainPlan, type OmegaContextConflict, type OmegaDecisionEvaluation, type OmegaTaskPrioritization, type OmegaStatus } from "./api";
import OmegaAuditPanel from "./OmegaAuditPanel";
import OmegaCoordinationPanel from "./OmegaCoordinationPanel";
import OmegaFunctionCenter from "./OmegaFunctionCenter";

export default function OmegaPanel() {
  const [status, setStatus] = useState<OmegaStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyModule, setBusyModule] = useState("");
  const [notice, setNotice] = useState("");
  const [objective, setObjective] = useState("");
  const [brainPlan, setBrainPlan] = useState<OmegaBrainPlan | null>(null);
  const [brainBusy, setBrainBusy] = useState(false);
  const [conflicts, setConflicts] = useState<OmegaContextConflict[]>([]);
  const [decisionSubject, setDecisionSubject] = useState("");
  const [decisionText, setDecisionText] = useState("");
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [decisionCase, setDecisionCase] = useState("Vyber bezpečnější postup");
  const [decisionOptionsJson, setDecisionOptionsJson] = useState(JSON.stringify([
    { option_id: "gradual", title: "Postupné zavedení", impact: 4, confidence: 0.9, reversibility: 5, risk: 2, cost: 100, evidence_refs: ["doplň skutečný odkaz na test nebo audit"] },
    { option_id: "replacement", title: "Úplná náhrada", impact: 5, confidence: 0.7, reversibility: 2, risk: 5, cost: 250, evidence_refs: ["doplň skutečný odkaz na analýzu"], external_effect: true }
  ], null, 2));
  const [decisionBudget, setDecisionBudget] = useState("200");
  const [decisionEvaluation, setDecisionEvaluation] = useState<OmegaDecisionEvaluation | null>(null);
  const [priorityTasksJson, setPriorityTasksJson] = useState(JSON.stringify([
    { task_id: "security-audit", title: "Security audit", state: "ready", impact: 5, urgency: 5, risk: 5, dependency_count: 0, blocking_others: true },
    { task_id: "documentation", title: "Update documentation", state: "ready", impact: 2, urgency: 2, risk: 1, dependency_count: 0, blocking_others: false },
    { task_id: "blocked-release", title: "Release blocked by approval", state: "blocked", impact: 5, urgency: 5, risk: 5, dependency_count: 2, blocking_others: true }
  ], null, 2));
  const [priorityBusy, setPriorityBusy] = useState(false);
  const [priorityResult, setPriorityResult] = useState<OmegaTaskPrioritization | null>(null);
  const [activeSection, setActiveSection] = useState("overview");
  const sectionLinks = [
    { id: "brain", title: "Centrální mozek", target: "CENTRAL BRAIN" },
    { id: "decision", title: "Rozhodovací centrum", target: "CENTRAL DECISION ENGINE" },
    { id: "priority", title: "Prioritizace úkolů", target: "CENTRAL PRIORITY CONTROL" },
    { id: "agents", title: "Registr agentů", target: "CENTRAL AGENT REGISTRY" },
    { id: "coordination", title: "Koordinace procesů", target: "OMEGA WORKFLOW" },
    { id: "memory", title: "Paměť a konflikty", target: "CONTEXT INTELLIGENCE" },
    { id: "audit", title: "Audit a historie", target: "AUDIT" },
  ];
  const openSection = (id: string, target: string) => {
    setActiveSection(id);
    const headings = Array.from(document.querySelectorAll<HTMLElement>(".omega-panel .subheading"));
    const heading = headings.find((item) => item.textContent?.toUpperCase().includes(target));
    heading?.scrollIntoView({ behavior: "smooth", block: "start" });
  };


  const refresh = useCallback(async () => {
    setError("");
    try {
      const [nextStatus, conflictResult] = await Promise.all([api.omegaStatus(), api.omegaContextConflicts()]);
      setStatus(nextStatus);
      setConflicts(conflictResult.conflicts);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA status unavailable");
      setStatus(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const createBrainPlan = async () => {
    setBrainBusy(true);
    setError("");
    setBrainPlan(null);
    try {
      setBrainPlan(await api.omegaBrainPlan(objective));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Central Brain planning failed");
    } finally {
      setBrainBusy(false);
    }
  };

  const recordDecision = async () => {
    setDecisionBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api.omegaRecordDecision({
        subject: decisionSubject.trim(),
        decision: decisionText.trim(),
        actor: "operator",
      });
      setNotice(result.conflict ? "Decision saved; a conflicting prior decision was flagged for review." : "Decision saved to OMEGA context memory.");
      setDecisionSubject("");
      setDecisionText("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save OMEGA decision");
    } finally {
      setDecisionBusy(false);
    }
  };

  const evaluateOptions = async () => {
    setDecisionBusy(true);
    setError("");
    setDecisionEvaluation(null);
    try {
      const options = JSON.parse(decisionOptionsJson) as Array<Record<string, unknown>>;
      const budget = decisionBudget.trim() ? Number(decisionBudget) : undefined;
      if (budget !== undefined && (!Number.isFinite(budget) || budget < 0)) throw new Error("Budget must be a non-negative number");
      setDecisionEvaluation(await api.omegaEvaluateDecision({ subject: decisionCase.trim(), options, budget }));
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA decision evaluation failed");
    } finally {
      setDecisionBusy(false);
    }
  };

  const prioritizeTasks = async () => {
    setPriorityBusy(true);
    setError("");
    setPriorityResult(null);
    try {
      const tasks = JSON.parse(priorityTasksJson) as Array<Record<string, unknown>>;
      setPriorityResult(await api.omegaPrioritizeTasks(tasks));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA task prioritization failed");
    } finally {
      setPriorityBusy(false);
    }
  };

  const setModuleState = async (moduleId: string, enabled: boolean) => {
    setBusyModule(moduleId);
    setError("");
    setNotice("");
    try {
      const result = await api.omegaSetModuleState(moduleId, enabled);
      setNotice(`${result.module_id} → ${result.state}`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA module action failed");
    } finally {
      setBusyModule("");
    }
  };

  return (
    <section className="panel omega-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">CENTRAL AUTHORITY</p><h2>OMEGA control plane</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading || !!busyModule}>Refresh</button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      <OmegaFunctionCenter />
      {loading ? <p className="muted">Loading OMEGA inventory...</p> : status ? <>
        <div className="omega-section-launcher">
          <div className="subheading">OMEGA · PŘEHLED HLAVNÍCH ČÁSTÍ</div>
          <p className="muted">Vyber část. Panel tě přesune přímo na její funkce a aktuální stav.</p>
          <div className="omega-section-grid">
            <button type="button" className={activeSection === "overview" ? "omega-section-card active" : "omega-section-card"} onClick={() => { setActiveSection("overview"); window.scrollTo({ top: 0, behavior: "smooth" }); }}>
              <strong>Celkový přehled</strong><small>Stav OMEGA, připravenost a napojení</small><span>{status.readiness.toUpperCase()}</span>
            </button>
            {sectionLinks.map((item) => <button type="button" key={item.id} className={activeSection === item.id ? "omega-section-card active" : "omega-section-card"} onClick={() => openSection(item.id, item.target)}>
              <strong>{item.title}</strong><small>Otevřít funkce a stav části</small><span>OTEVŘÍT ČÁST →</span>
            </button>)}
          </div>
          <div className="omega-completion-summary">
            <div><strong>{status.enabled_count}/{status.module_count}</strong><small>aktivní moduly</small></div>
            <div><strong>{status.initialized_service_count}/{status.service_count}</strong><small>inicializované služby</small></div>
            <div><strong>{status.agent_fleet.configured_handler_count}/{status.agent_count}</strong><small>agenti s handlerem</small></div>
            <div><strong>{status.production_ready ? "ANO" : "NE"}</strong><small>produkční certifikace</small></div>
          </div>
        </div>

        <div className="status-list">
          <div className="status-row"><span>Central Brain</span><strong>{status.central_brain.version} · {status.central_brain.mode}</strong></div>
          <div className="status-row"><span>Autonomous execution</span><strong>DISABLED</strong></div>
          <div className="status-row"><span>Authority</span><strong className="status-good">{status.authority.module_id} · {status.authority.state}</strong></div>
          <div className="status-row"><span>Readiness</span><strong>{status.readiness.toUpperCase()}</strong></div>
          <div className="status-row"><span>Production certification</span><strong className="status-bad">{status.production_ready ? "CERTIFIED" : "NOT CERTIFIED"}</strong></div>
          <div className="status-row"><span>Kernel modules</span><strong>{status.enabled_count} / {status.module_count} enabled</strong></div>
          <div className="status-row"><span>Initialized services</span><strong>{status.initialized_service_count} / {status.service_count}</strong></div>
          <div className="status-row"><span>Registered specialist roles</span><strong>{status.agent_count}</strong></div>
          <div className="status-row"><span>Configured runtime handlers</span><strong>{status.agent_fleet.configured_handler_count} / {status.agent_count}</strong></div>
          <div className="status-row"><span>Queued agent tasks</span><strong>{status.agent_fleet.queued_count}</strong></div>
          <div className="status-row"><span>Maximum handler concurrency</span><strong>{status.agent_fleet.max_concurrency}</strong></div>
          <div className="status-row"><span>Coordinated workflows</span><strong>{status.agent_coordination.workflow_count}</strong></div>
          <div className="status-row"><span>Workflow execution</span><strong>{status.agent_coordination.automatic_execution ? "AUTOMATIC" : "EXPLICIT HOST DISPATCH"}</strong></div>
          <div className="status-row"><span>Linked external components</span><strong>{status.external_component_count}</strong></div>
        </div>
        <div className="subheading">CENTRAL BRAIN · objective planner</div>
        <p className="muted">Zadej cíl. OMEGA jej rozdělí na kroky, přiřadí odborné agenty a vyhodnotí riziko. Plán nic nespouští ani nemění systém.</p>
        <textarea aria-label="OMEGA objective" value={objective} onChange={(event) => setObjective(event.target.value)} maxLength={4000} placeholder="Např. Prověř zabezpečení kernelu a navrhni opravy..." />
        <button className="primary" onClick={() => void createBrainPlan()} disabled={brainBusy || !objective.trim()}>{brainBusy ? "Planning..." : "Create OMEGA plan"}</button>
        {brainPlan && <div className="brain-plan" aria-live="polite">
          <div className="status-row"><span>Domain</span><strong>{brainPlan.domain}</strong></div>
          <div className="status-row"><span>Risk</span><strong>{brainPlan.risk_level.toUpperCase()}</strong></div>
          <div className="status-row"><span>Decision</span><strong>{brainPlan.decision}</strong></div>
          <p className="muted">{brainPlan.rationale}</p>
          {brainPlan.steps.map((step) => <div className="status-row" key={step.step_id}><span><strong>{step.title}</strong><small>{step.purpose}</small></span><strong>{step.owner_agent_id}{step.requires_human_approval ? " · approval" : ""}</strong></div>)}
          <p className="muted">Execution authorized: NO</p>
        </div>}
        <div className="subheading">CENTRAL DECISION ENGINE · evidence-based comparison</div>
        <p className="muted">Porovná 2–10 variant podle dopadu, jistoty, vratnosti, rizika, nákladů a doložených důkazů. Výsledek je doporučení; OMEGA nic sama neprovede.</p>
        <label>Rozhodovací případ<input value={decisionCase} onChange={(event) => setDecisionCase(event.target.value)} maxLength={300} /></label>
        <label>Rozpočet<input type="number" min="0" value={decisionBudget} onChange={(event) => setDecisionBudget(event.target.value)} /></label>
        <label>Varianty (JSON) – uprav hodnoty a skutečné odkazy na důkazy<textarea value={decisionOptionsJson} onChange={(event) => setDecisionOptionsJson(event.target.value)} rows={12} /></label>
        <button className="primary" onClick={() => void evaluateOptions()} disabled={decisionBusy || !decisionCase.trim()}>{decisionBusy ? "Evaluating..." : "Evaluate alternatives"}</button>
        {decisionEvaluation && <div className="brain-plan" aria-live="polite">
          <div className="status-row"><span>Decision status</span><strong>{decisionEvaluation.status}</strong></div>
          <div className="status-row"><span>Recommended option</span><strong>{decisionEvaluation.recommended_option_id ?? "HUMAN REVIEW REQUIRED"}</strong></div>
          <div className="status-row"><span>Human approval</span><strong>{decisionEvaluation.approval_required ? "REQUIRED" : "STILL REQUIRED FOR FINAL DECISION"}</strong></div>
          <div className="status-row"><span>Execution</span><strong>DISABLED</strong></div>
          {decisionEvaluation.reason_codes.map((code) => <p className="muted" key={code}>{code}</p>)}
          {decisionEvaluation.ranked_options.map((option) => <div className="status-row" key={option.option_id}>
            <span><strong>{option.title}</strong><small>Risk {option.risk}/5 · confidence {option.confidence} · evidence {option.evidence_refs.length} · budget {option.budget_fit ? "fit" : "exceeded"}</small></span>
            <strong>{option.score.toFixed(2)} pts</strong>
          </div>)}
        </div>}
        <div className="subheading">CENTRAL PRIORITY CONTROL · task order</div>
        <p className="muted">OMEGA seřadí úkoly podle dopadu, naléhavosti, rizika a blokování dalších úkolů. Zablokované úkoly nikdy neoznačí jako další proveditelný krok.</p>
        <label>Fronta úkolů (JSON)<textarea value={priorityTasksJson} onChange={(event) => setPriorityTasksJson(event.target.value)} rows={10} /></label>
        <button className="primary" onClick={() => void prioritizeTasks()} disabled={priorityBusy}>{priorityBusy ? "Prioritizing..." : "Prioritize tasks"}</button>
        {priorityResult && <div className="brain-plan" aria-live="polite">
          <div className="status-row"><span>Priority status</span><strong>{priorityResult.status}</strong></div>
          <div className="status-row"><span>Recommended next task</span><strong>{priorityResult.recommended_next_task_id ?? "NO ACTIONABLE TASK"}</strong></div>
          <div className="status-row"><span>Execution</span><strong>DISABLED</strong></div>
          {priorityResult.ranked_tasks.map((task) => <div className="status-row" key={task.task_id}>
            <span><strong>{task.title}</strong><small>{task.state} · impact {task.impact}/5 · urgency {task.urgency}/5 · risk {task.risk}/5{task.blocking_others ? " · blocks others" : ""}</small></span>
            <strong>{task.actionable ? task.score : "BLOCKED"}</strong>
          </div>)}
        </div>}
        <div className="subheading">CENTRAL AGENT REGISTRY · 40 specialist roles</div>
        <p className="muted">OMEGA čte skutečný registr AgentFleet. Stav handleru ukazuje, zda hostitel dodal běhovou implementaci; samotná registrace agenta žádné oprávnění ani spuštění nezajišťuje.</p>
        <div className="status-row"><span>Registered specialist roles</span><strong>{status.agent_fleet.agents.length}</strong></div>
        <div className="status-row"><span>Configured runtime handlers</span><strong>{status.agent_fleet.configured_handler_count} / {status.agent_fleet.agent_count}</strong></div>
        <div className="table-wrap"><table><thead><tr><th>Agent</th><th>Domain / mission</th><th>Reports to</th><th>Runtime</th></tr></thead><tbody>
          {status.agent_fleet.agents.map((agent) => <tr key={agent.agent_id}>
            <td><strong>{agent.agent_id} · {agent.name}</strong></td>
            <td>{agent.domain}<small>{agent.mission}</small></td>
            <td>{agent.reports_to}</td>
            <td><span className={agent.handler_configured ? "status-good" : "status-bad"}>{agent.handler_configured ? "HANDLER READY" : "NOT CONFIGURED"}</span></td>
          </tr>)}
        </tbody></table></div>
        <OmegaCoordinationPanel />
        <div className="subheading">CONTEXT INTELLIGENCE · persistent memory</div>
        <div className="status-list">
          <div className="status-row"><span>Saved decisions</span><strong>{status.context_intelligence.decisions}</strong></div>
          <div className="status-row"><span>Recorded module relations</span><strong>{status.context_intelligence.module_relations}</strong></div>
          <div className="status-row"><span>Agent reviews</span><strong>{status.context_intelligence.agent_reviews}</strong></div>
          <div className="status-row"><span>Open conflicts</span><strong className={status.context_intelligence.open_conflicts ? "status-bad" : "status-good"}>{status.context_intelligence.open_conflicts}</strong></div>
        </div>
        <p className="muted">Rozhodnutí se ukládají do trvalé paměti. Rozpor s předchozím rozhodnutím se označí k lidskému přezkoumání; sám nic neaktivuje.</p>
        <div className="form-grid">
          <label>Oblast / předmět<input value={decisionSubject} onChange={(event) => setDecisionSubject(event.target.value)} maxLength={300} placeholder="Např. worldcore.identity" /></label>
          <label>Rozhodnutí<textarea value={decisionText} onChange={(event) => setDecisionText(event.target.value)} maxLength={2000} placeholder="Zapiš rozhodnutí, které má OMEGA uchovat..." /></label>
        </div>
        <button className="secondary" onClick={() => void recordDecision()} disabled={decisionBusy || !decisionSubject.trim() || !decisionText.trim()}>{decisionBusy ? "Saving..." : "Save decision to OMEGA memory"}</button>
        <div className="subheading">Open conflicts · requires review</div>
        {conflicts.length ? <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Severity</th><th>Conflict</th><th>Status</th></tr></thead><tbody>
          {conflicts.map((conflict) => <tr key={conflict.conflict_id}><td><strong>{conflict.subject}</strong><small>{conflict.source_type} · {conflict.source_id.slice(0, 12)}</small></td><td><span className="state">{conflict.severity.toUpperCase()}</span></td><td>{conflict.description}</td><td><span className="status-bad">OPEN</span></td></tr>)}
        </tbody></table></div> : <p className="muted">No open context conflicts.</p>}
        <div className="subheading">Live module dependency graph</div>
        <p className="muted">Tato mapa se čte z aktuálního registru kernelu, nikoli z ručně zadaného seznamu.</p>
        <div className="status-row"><span>Graph source</span><strong>Kernel module registry</strong></div>
        <div className="status-row"><span>Dependency edges</span><strong>{status.modules.reduce((total, module) => total + module.dependencies.length, 0)}</strong></div>
        <div className="subheading">Module command center</div>
        <p className="muted">OMEGA controls registered module lifecycle. The kernel validates dependencies and persists audited state changes.</p>
        <div className="table-wrap"><table><thead><tr><th>Module</th><th>Version</th><th>State</th><th>Command</th></tr></thead><tbody>
          {status.modules.map((module) => <tr key={module.module_id}>
            <td><strong>{module.module_id}</strong><small>{module.dependencies.length ? `Depends on: ${module.dependencies.join(", ")}` : "No declared dependencies"}</small></td>
            <td>{module.version}</td>
            <td><span className="state">{module.state}</span></td>
            <td>{module.module_id === status.authority.module_id ? <span className="muted">Protected</span> : <button className="secondary" disabled={!!busyModule || (module.state !== "enabled" && module.state !== "disabled" && module.state !== "registered")} onClick={() => void setModuleState(module.module_id, module.state !== "enabled")}>{busyModule === module.module_id ? "Working..." : module.state === "enabled" ? "Disable" : "Enable"}</button>}</td>
          </tr>)}
        </tbody></table></div>
        <div className="subheading">Initialized service inventory</div>
        <div className="table-wrap"><table><thead><tr><th>Service</th><th>Implementation</th><th>Binding</th></tr></thead><tbody>
          {Object.entries(status.services).map(([name, service]) => <tr key={name}>
            <td><strong>{name}</strong></td><td>{service.implementation ?? "—"}</td><td><span className="state">{service.initialized ? "bound" : "missing"}</span></td>
          </tr>)}
        </tbody></table></div>
        <div className="subheading">External component inventory</div>
        <div className="table-wrap"><table><thead><tr><th>Component</th><th>Role</th><th>Integration state</th></tr></thead><tbody>
          {status.external_components.map((component) => <tr key={component.path}>
            <td><strong>{component.repository}</strong><small>{component.commit.slice(0, 12)}</small></td>
            <td>{component.role}</td>
            <td><span className="state">{component.integration_state.replaceAll("_", " ")}</span></td>
          </tr>)}
        </tbody></table></div>
      </> : <p className="muted">OMEGA could not be reached.</p>}
      <OmegaAuditPanel />
    </section>
  );
}
