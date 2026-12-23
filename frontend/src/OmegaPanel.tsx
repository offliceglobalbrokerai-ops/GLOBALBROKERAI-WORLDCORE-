import { useCallback, useEffect, useState } from "react";
import { api, type OmegaStatus } from "./api";

export default function OmegaPanel() {
  const [status, setStatus] = useState<OmegaStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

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

  return (
    <section className="panel omega-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">CENTRAL AUTHORITY</p><h2>OMEGA control plane</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      {loading ? <p className="muted">Loading OMEGA inventory...</p> : status ? <>
        <div className="status-list">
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
