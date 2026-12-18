import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type WorkforceRequest, type WorkforceWorker } from "./api";

export default function WorkforcePanel() {
  const [workers, setWorkers] = useState<WorkforceWorker[]>([]);
  const [providers, setProviders] = useState<string[]>([]);
  const [requests, setRequests] = useState<WorkforceRequest[]>([]);
  const [objective, setObjective] = useState("");
  const [taskType, setTaskType] = useState("research");
  const [selected, setSelected] = useState<string[]>([]);
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("qwen2.5:latest");
  const [busy, setBusy] = useState(false);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [catalogue, history, providerList] = await Promise.all([api.workforceWorkers(), api.workforceRequests(), api.providers()]);
      setWorkers(catalogue.workers);
      setProviders(providerList.providers);
      if (providerList.providers.length && !providerList.providers.includes(provider)) setProvider(providerList.providers[0]);
      setRequests(history.requests);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Workforce data could not be loaded");
    } finally {
      setLoading(false);
    }
  }, [provider]);

  useEffect(() => { void refresh(); }, [refresh]);

  const hasActiveRun = requests.some((item) => item.status === "running" || item.status === "cancel_requested");
  useEffect(() => {
    if (!hasActiveRun) return;
    const intervalId = window.setInterval(() => { void refresh(); }, 2000);
    return () => window.clearInterval(intervalId);
  }, [hasActiveRun, refresh]);

  function toggleWorker(id: string) {
    setSelected((current) => current.includes(id) ? current.filter((value) => value !== id) : current.length < 4 ? [...current, id] : current);
  }

  async function createRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!objective.trim() || !provider || !model.trim()) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await api.createWorkforceRequest({
        objective: objective.trim(), task_type: taskType, provider, model: model.trim(),
        worker_ids: selected, action_type: "draft"
      });
      setObjective(""); setSelected([]);
      setNotice("Work request created. Review the proposed specialist plan below.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Work request could not be created");
    } finally { setBusy(false); }
  }

  async function runRequest(item: WorkforceRequest) {
    setBusy(true); setError(""); setNotice("");
    try {
      await api.runWorkforceRequest(item.request_id);
      setNotice("Specialist steps completed. Review the result before using it.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Workforce execution failed");
      await refresh();
    } finally { setBusy(false); }
  }

  async function cancelRequest(item: WorkforceRequest) {
    setCancellingId(item.request_id); setError(""); setNotice("");
    try {
      await api.cancelWorkforceRequest(item.request_id);
      setNotice("Cancellation requested. A running provider call may finish before the workflow stops.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Cancellation could not be requested");
    } finally { setCancellingId(null); }
  }

  async function decide(item: WorkforceRequest, decision: "approved" | "rejected") {
    setBusy(true); setError(""); setNotice("");
    try {
      await api.decideWorkforceRequest(item.request_id, decision);
      setNotice(decision === "approved" ? "Approval recorded." : "Request rejected.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Decision could not be recorded");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel workforce-panel" aria-labelledby="workforce-title">
      <div className="panel-heading">
        <div><p className="eyebrow">STAGE 03 / AI WORKFORCE</p><h2 id="workforce-title">AI specialist team</h2></div>
        <span className="tag">{workers.length} SPECIALISTS · {providers.length} PROVIDERS</span>
      </div>
      <p className="muted">Create a bounded work request, assign up to four specialists and run a sequential review workflow through the explicitly selected provider. Outputs are drafts, not external actions.</p>
      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <div className="workforce-notice" role="status">{notice}</div>}
      <form onSubmit={createRequest}>
        <label htmlFor="workforce-objective">What should the AI team deliver?</label>
        <textarea id="workforce-objective" value={objective} onChange={(event) => setObjective(event.target.value)} rows={4} maxLength={20000} required placeholder="Describe the outcome, relevant context and constraints..." />
        <div className="field-row">
          <div><label htmlFor="workforce-type">Work category</label><select id="workforce-type" value={taskType} onChange={(event) => setTaskType(event.target.value)}>
            <option value="research">Research</option><option value="business">Business</option><option value="writing">Writing</option><option value="development">Development</option><option value="marketing">Marketing</option><option value="education">Education</option><option value="data">Data and analytics</option><option value="operations">Operations</option><option value="personal">Personal planning</option>
          </select></div>
          <div><label htmlFor="workforce-provider">Explicit provider</label><select id="workforce-provider" value={provider} onChange={(event) => setProvider(event.target.value)} disabled={!providers.length} required>{providers.map((item) => <option key={item} value={item}>{item}</option>)}</select></div>
          <div><label htmlFor="workforce-model">Model</label><input id="workforce-model" value={model} onChange={(event) => setModel(event.target.value)} required /></div>
        </div>
        <div className="subheading">Assign specialists (optional, maximum four)</div>
        <div className="workforce-worker-grid">
          {workers.map((worker) => <label className="workforce-worker" key={worker.worker_id}>
            <input type="checkbox" checked={selected.includes(worker.worker_id)} disabled={!selected.includes(worker.worker_id) && selected.length >= 4} onChange={() => toggleWorker(worker.worker_id)} />
            <span><strong>{worker.name}</strong><small>{worker.description}</small><small>{worker.capabilities.join(" · ")}</small></span>
          </label>)}
        </div>
        <button className="primary" type="submit" disabled={busy || !objective.trim() || !providers.length}>{busy ? "Saving..." : "Create specialist work plan"}</button>
      </form>
      <div className="panel-heading workforce-history-heading"><div><p className="eyebrow">PERSONAL WORK QUEUE</p><h3>Work requests</h3></div><button className="secondary" type="button" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
      {loading ? <p className="muted">Loading workforce...</p> : requests.length === 0 ? <p className="empty">No workforce requests yet.</p> : requests.map((item) => <article className="workforce-request" key={item.request_id}>
        <div className="workforce-request-head"><div><strong>{item.objective.slice(0, 130)}{item.objective.length > 130 ? "…" : ""}</strong><small>{item.request_id} · {item.provider} / {item.model}</small></div><span className={`state state-${item.status}`}>{item.status}</span></div>
        <div className="workforce-progress"><span>Progress</span><strong>{Math.min(item.current_step ?? 0, item.plan.length)} / {item.plan.length} steps</strong><div className="workforce-progress-track"><i style={{ width: `${Math.min(100, ((item.current_step ?? 0) / Math.max(1, item.plan.length)) * 100)}%` }} /></div></div><div className="workforce-steps">{item.plan.map((step, index) => <div className={(item.current_step ?? 0) > index ? "step-complete" : ""} key={step.step_id}><span>{String(index + 1).padStart(2, "0")}</span><strong>{step.title}</strong><small>{step.worker_name ?? step.worker_id}</small></div>)}</div>
        {["planned", "approved"].includes(item.status) && <button className="primary workforce-run" type="button" disabled={busy} onClick={() => void runRequest(item)}>Run specialist workflow</button>}
        {["planned", "approved", "awaiting_approval", "running"].includes(item.status) && <button className="secondary workforce-cancel" type="button" disabled={cancellingId === item.request_id} onClick={() => void cancelRequest(item)}>{cancellingId === item.request_id ? "Stopping..." : item.status === "running" ? "Request stop" : "Cancel request"}</button>}
        {item.status === "awaiting_approval" && <div className="workforce-actions"><button className="secondary" type="button" disabled={busy} onClick={() => void decide(item, "approved")}>Approve</button><button className="secondary" type="button" disabled={busy} onClick={() => void decide(item, "rejected")}>Reject</button></div>}
        {item.result && <details className="workforce-result"><summary>View generated result</summary><pre>{item.result}</pre></details>}
        {item.error_code && <p className="hint">Execution failed ({item.error_code}). Create a new request after resolving the issue.</p>}
      </article>)}
    </section>
  );
}
