import { useCallback, useEffect, useState } from "react";
import { api, type OmegaBrainPlan, type OmegaStatus } from "./api";

export default function OmegaPanel() {
  const [status, setStatus] = useState<OmegaStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busyModule, setBusyModule] = useState("");
  const [notice, setNotice] = useState("");
  const [objective, setObjective] = useState("");
  const [brainPlan, setBrainPlan] = useState<OmegaBrainPlan | null>(null);
  const [brainBusy, setBrainBusy] = useState(false);

  const refresh = useCallback(async () => {
    setError("");
    try {
      setStatus(await api.omegaStatus());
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
      {loading ? <p className="muted">Loading OMEGA inventory...</p> : status ? <>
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
    </section>
  );
}
