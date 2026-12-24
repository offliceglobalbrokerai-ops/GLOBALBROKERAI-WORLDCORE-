import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type EntitlementCatalogue, type Plugin, type Task } from "./api";
import PicoPanel from "./PicoPanel";
import IntelligencePanel from "./IntelligencePanel";
import OmniogenControlDeck from "./OmniogenControlDeck";
import TenantRuntimePanel from "./TenantRuntimePanel";

type Snapshot = {
  healthy: boolean;
  providers: string[];
  tasks: Task[];
  modules: Array<{ module_id: string; version: string; state: string }>;
  plugins: Plugin[];
  entitlements: EntitlementCatalogue | null;
};

const empty: Snapshot = { healthy: false, providers: [], tasks: [], modules: [], plugins: [], entitlements: null };

function App() {
  const [data, setData] = useState<Snapshot>(empty);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [prompt, setPrompt] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("qwen2.5:latest");
  const [missionContracts, setMissionContracts] = useState<Array<{ mission_id: string; purpose: string; status: string; used_steps: number; max_steps: number }>>([]);
  const [missionContractId, setMissionContractId] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [health, providers, tasks, modules, plugins, entitlements, missions] = await Promise.all([
        api.health(), api.providers(), api.tasks(), api.modules(), api.plugins(), api.entitlements(), api.missions()
      ]);
      setMissionContracts(missions.missions);
      const activeMissions = missions.missions.filter((mission) => mission.status === "active");
      if (!missionContractId || !activeMissions.some((mission) => mission.mission_id === missionContractId)) setMissionContractId(activeMissions[0]?.mission_id ?? "");
      setData({ healthy: health.status === "ok", providers: providers.providers, tasks: tasks.tasks, modules: modules.modules, plugins: plugins.plugins, entitlements });
      if (providers.providers.length && !providers.providers.includes(provider)) setProvider(providers.providers[0]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "API connection failed");
      setData(empty);
    } finally {
      setLoading(false);
    }
  }, [provider, missionContractId]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!prompt.trim() || !provider || !model.trim() || !missionContractId) return;
    setBusy(true);
    setError("");
    try {
      const task = await api.createTask({ prompt: prompt.trim(), provider, model: model.trim(), mission_contract_id: missionContractId });
      setPrompt("");
      await api.runTask(task.task_id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task execution failed");
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function runQueued(task: Task) {
    setBusy(true);
    setError("");
    try {
      await api.runTask(task.task_id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task execution failed");
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  const counts = {
    total: data.tasks.length,
    queued: data.tasks.filter((task) => task.status === "queued").length,
    succeeded: data.tasks.filter((task) => task.status === "succeeded").length,
    failed: data.tasks.filter((task) => task.status === "failed").length
  };

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">W</span><div><strong>WORLDCORE</strong><small>LOCAL INTELLIGENCE PLATFORM</small></div></div>
        <div className="top-actions"><span className={data.healthy ? "connection online" : "connection"}><i />{data.healthy ? "API CONNECTED" : "API OFFLINE"}</span><button className="secondary" onClick={() => void refresh()} disabled={loading || busy}>Refresh</button></div>
      </header>

      <section className="intro">
        <div><p className="eyebrow">OMNIOGEN / TECHNICAL OPERATIONS</p><h1>OMNIOGEN Control Center</h1><p className="muted">Řízení autonomních agentů, oprávnění, důkazů provedení, kernelu a pluginů v jednom operačním centru.</p></div>
        <div className="local-pill">LOCAL-FIRST <span>·</span> NO PAID FALLBACK</div>
      </section>

      <OmniogenControlDeck onMissionCreated={() => { void refresh(); }} />
      <TenantRuntimePanel />

      {error && <div className="alert" role="alert">{error}</div>}

      {data.entitlements && <section className="panel entitlement-panel">
        <div className="panel-heading"><div><p className="eyebrow">PRODUCT ACCESS</p><h2>Free Core protection</h2></div><span className="status-good">PERMANENT FREE</span></div>
        <p className="muted">The core platform remains available without payment, expiry, remote licence checks or paid-provider fallback.</p>
        <div className="status-list">
          <StatusRow label="Free Core" value={data.entitlements.free_core.permanent && !data.entitlements.free_core.expires ? "Always active" : "Unavailable"} good={data.entitlements.free_core.permanent && !data.entitlements.free_core.expires} />
          <StatusRow label="Billing required for Free" value={data.entitlements.billing_required_for_free ? "Yes" : "No"} good={!data.entitlements.billing_required_for_free} />
          <StatusRow label="Remote licence validation" value={data.entitlements.remote_license_validation ? "Enabled" : "Not required"} good={!data.entitlements.remote_license_validation} />
          <StatusRow label="Premium grants" value={data.entitlements.premium.status === "partially_granted" ? "Some grants configured" : "No grants configured"} good={false} />
        </div>
        <div className="subheading">Included Free Core capabilities</div>
        <div className="chips">{data.entitlements.free_core.features.map((feature) => <span className="chip" key={feature}>{feature}</span>)}</div>
        <div className="subheading">Optional Premium catalogue</div>
        <div className="chips">{data.entitlements.premium.features.map((feature) => <span className="chip" key={feature.feature_id}>{feature.title} · {feature.grant_enabled ? "GRANTED" : "NOT GRANTED"} · {feature.implementation_status.toUpperCase()}</span>)}</div><p className="muted">{data.entitlements.premium.notice}</p>
      </section>}

      <section className="metrics">
        <Metric label="Tasks" value={counts.total} />
        <Metric label="Queued" value={counts.queued} />
        <Metric label="Succeeded" value={counts.succeeded} />
        <Metric label="Failed" value={counts.failed} />
      </section>

      <section className="workspace">
        <div className="panel task-panel">
          <div className="panel-heading"><div><p className="eyebrow">AI ORCHESTRATOR</p><h2>New task</h2></div><span className="tag">EXPLICIT ROUTING</span></div>
          <form onSubmit={submitTask}>
            <label htmlFor="prompt">Prompt</label>
            <textarea id="prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe the task for your selected local model..." required rows={5} maxLength={100000} />
            <div className="field-row">
              <div><label htmlFor="provider">Provider</label><select id="provider" value={provider} onChange={(event) => setProvider(event.target.value)} disabled={!data.providers.length}>{data.providers.map((item) => <option key={item} value={item}>{item}</option>)}</select></div>
              <div><label htmlFor="model">Model</label><input id="model" value={model} onChange={(event) => setModel(event.target.value)} required /></div>
            </div>
            <div className="field-row">
              <div><label htmlFor="mission-contract">OMNIOGEN Mission Contract</label><select id="mission-contract" value={missionContractId} onChange={(event) => setMissionContractId(event.target.value)} required><option value="">Vyber aktivní kontrakt</option>{missionContracts.filter((mission) => mission.status === "active").map((mission) => <option key={mission.mission_id} value={mission.mission_id}>{mission.purpose.slice(0, 70)} · {mission.used_steps}/{mission.max_steps}</option>)}</select></div>
            </div>
            <button className="primary" type="submit" disabled={busy || !data.providers.length || !prompt.trim() || !missionContractId}>{busy ? "Working..." : "Create and run governed task"}</button>
            {!data.providers.length && <p className="hint">No provider registered. Configure a local provider in the backend first.</p>}
            {!missionContracts.some((mission) => mission.status === "active") && <p className="hint">Nejdříve vytvoř aktivní Mission Contract v OMNIOGEN Control Center. Úkol bez kontraktu nelze spustit.</p>}
          </form>
        </div>

        <div className="panel">
          <div className="panel-heading"><div><p className="eyebrow">RUNTIME</p><h2>System status</h2></div><span className={data.healthy ? "status-good" : "status-bad"}>{data.healthy ? "HEALTHY" : "UNAVAILABLE"}</span></div>
          <div className="status-list"><StatusRow label="FastAPI service" value={data.healthy ? "Online" : "Offline"} good={data.healthy} /><StatusRow label="AI providers" value={String(data.providers.length)} good={data.providers.length > 0} /><StatusRow label="Kernel modules" value={String(data.modules.length)} good /><StatusRow label="Plugin manifests" value={String(data.plugins.length)} good /></div>
          <div className="subheading">Registered providers</div><div className="chips">{data.providers.length ? data.providers.map((item) => <span className="chip" key={item}>{item}</span>) : <span className="muted">No providers available</span>}</div>
        </div>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading"><div><p className="eyebrow">PERSISTENT QUEUE</p><h2>Recent tasks</h2></div><span className="tag">{data.tasks.length} RECORDS</span></div>
        {loading ? <p className="muted">Loading task records...</p> : data.tasks.length === 0 ? <p className="empty">No tasks yet. Create one using the orchestrator panel.</p> : (
          <div className="table-wrap"><table><thead><tr><th>Task</th><th>Provider / model</th><th>Status</th><th>Action</th></tr></thead><tbody>
            {data.tasks.map((task) => <tr key={task.task_id}><td><strong>{task.prompt.slice(0, 72)}{task.prompt.length > 72 ? "…" : ""}</strong><small>{task.task_id}</small></td><td>{task.provider}<small>{task.model}</small></td><td><span className={`state state-${task.status}`}>{task.status}</span></td><td>{task.status === "queued" ? <button className="text-button" disabled={busy} onClick={() => void runQueued(task)}>Run</button> : <span className="muted">—</span>}</td></tr>)}
          </tbody></table></div>
        )}
      </section>

      <PicoPanel />
      <IntelligencePanel />

      <section className="lower-grid">
        <div className="panel"><div className="panel-heading"><div><p className="eyebrow">KERNEL</p><h2>Modules</h2></div></div>{data.modules.length ? data.modules.map((item) => <div className="list-row" key={item.module_id}><strong>{item.module_id}</strong><span>{item.version} · {item.state}</span></div>) : <p className="muted">No kernel modules registered.</p>}</div>
        <div className="panel"><div className="panel-heading"><div><p className="eyebrow">EXTENSIONS</p><h2>Plugins</h2></div></div>{data.plugins.length ? data.plugins.map((item) => <div className="list-row" key={item.plugin_id}><strong>{item.plugin_id}</strong><span>{item.version} · {item.state}</span></div>) : <p className="muted">No plugins registered.</p>}</div>
      </section>
      <footer>WORLDCORE IDE · LOCAL CONTROL SURFACE · API data is served by your own backend.</footer>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <article className="metric"><span>{label}</span><strong>{value}</strong></article>;
}

function StatusRow({ label, value, good }: { label: string; value: string; good: boolean }) {
  return <div className="status-row"><span>{label}</span><strong className={good ? "status-good" : "status-bad"}>{value}</strong></div>;
}

export default App;
