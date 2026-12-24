import { useCallback, useEffect, useState } from "react";
import { api, type OmegaAgentRole, type OmegaContextConflict, type OmegaWorkflow } from "./api";

function stateClass(state: string): string {
  if (["completed", "succeeded", "queued", "ready"].includes(state)) return "status-good";
  if (["failed", "paused_conflict", "cancelled", "awaiting_approval"].includes(state)) return "status-bad";
  if (state === "review_pending") return "state-review-pending";
  return "state";
}

function compact(value: unknown): string {
  if (value == null) return "—";
  if (typeof value === "string") return value;
  try { return JSON.stringify(value); } catch { return String(value); }
}

export default function OmegaCoordinationPanel() {
  const [workflows, setWorkflows] = useState<OmegaWorkflow[]>([]);
  const [agents, setAgents] = useState<OmegaAgentRole[]>([]);
  const [conflicts, setConflicts] = useState<OmegaContextConflict[]>([]);
  const [runtime, setRuntime] = useState({ configuredHandlers: 0, queuedTasks: 0 });
  const [objective, setObjective] = useState("");
  const [pauseReason, setPauseReason] = useState("");
  const [conflictResolution, setConflictResolution] = useState("");
  const [reviewFeedback, setReviewFeedback] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [workflowResult, agentResult, status, conflictResult] = await Promise.all([
        api.omegaWorkflows(), api.omegaAgents(), api.omegaStatus(), api.omegaContextConflicts(),
      ]);
      const active = workflowResult.workflows.filter((item) =>
        ["queued", "running", "failed", "paused_conflict", "review_pending"].includes(item.status)
      );
      await Promise.all(active.map((item) => api.omegaReconcileWorkflow(item.workflow_id).catch(() => null)));
      const reconciled = active.length ? await api.omegaWorkflows() : workflowResult;
      setWorkflows(reconciled.workflows);
      setAgents(agentResult.agents);
      setConflicts(conflictResult.conflicts);
      setRuntime({
        configuredHandlers: status.agent_fleet.configured_handler_count,
        queuedTasks: status.agent_fleet.queued_count,
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA coordination data unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  const perform = async (key: string, operation: () => Promise<unknown>, success: string) => {
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await operation();
      setNotice(success);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Workflow operation failed");
    } finally {
      setBusy("");
    }
  };

  const create = async () => {
    if (!objective.trim()) return;
    setBusy("create");
    setError("");
    setNotice("");
    try {
      const created = await api.omegaCreateWorkflow(objective.trim(), 3);
      setObjective("");
      setNotice(created.approval_required
        ? "Workflow created. It is waiting for explicit human approval."
        : "Workflow created. Its first dependency-ready step can now be dispatched.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create workflow");
    } finally {
      setBusy("");
    }
  };

  return (
    <section className="panel omega-coordination-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">SPECIALIST WORKFORCE · DEPENDENCIES · APPROVALS</p><h2>OMEGA agent coordination</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading || !!busy}>Refresh</button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}
      <div className="status-list">
        <div className="status-row"><span>Registered specialist roles</span><strong>{agents.length}</strong></div>
        <div className="status-row"><span>Stored workflows</span><strong>{workflows.length}</strong></div>
        <div className="status-row"><span>Explicit handler adapters</span><strong>{runtime.configuredHandlers}/{agents.length} configured</strong></div>
      </div>
      <p className="muted">OMEGA schedules durable tasks and dependency order. A task runs only when the host has explicitly registered an asynchronous handler for its agent role. Creating or dispatching a workflow does not grant system permissions.</p>
      <div className="status-row"><span>Queued specialist tasks</span><strong>{runtime.queuedTasks}</strong></div>
      <button className="secondary" onClick={() => void perform("run-agent-batch", () => api.omegaRunAgents(), "Configured agent handlers processed the queued batch.")} disabled={!!busy || runtime.configuredHandlers === 0 || runtime.queuedTasks === 0}>Run queued specialist tasks</button>
      <div className="subheading">Create coordinated objective</div>
      <textarea aria-label="Workflow objective" value={objective} onChange={(event) => setObjective(event.target.value)} maxLength={4000} placeholder="Describe the complete objective for OMEGA to decompose into specialist work..." />
      <button className="primary" onClick={() => void create()} disabled={busy === "create" || !objective.trim()}>{busy === "create" ? "Creating..." : "Create agent workflow"}</button>
      <div className="subheading">Workflow queue</div>
      {loading ? <p className="muted">Loading workflows...</p> : workflows.length === 0 ? <p className="muted">No coordinated workflows yet.</p> : workflows.map((workflow) => {
        const workflowConflict = conflicts.find((item) => item.source_id === workflow.workflow_id && item.status === "open");
        return (
        <article className="card workflow-card" key={workflow.workflow_id}>
          <div className="panel-heading">
            <div><strong>{workflow.objective}</strong><small>{workflow.workflow_id}</small></div>
            <strong className={stateClass(workflow.status)}>{workflow.status.replaceAll("_", " ").toUpperCase()}</strong>
          </div>
          <div className="status-row"><span>Domain / risk</span><strong>{workflow.domain} · {workflow.risk_level}</strong></div>
          <div className="status-row"><span>Approval</span><strong>{workflow.approval_required ? workflow.approved_by ? `Approved by ${workflow.approved_by}` : "Required" : "Not required"}</strong></div>
          {workflowConflict && <div className="alert" role="status"><strong>{workflowConflict.severity.toUpperCase()} CONFLICT</strong><p>{workflowConflict.description}</p><small>{workflowConflict.conflict_id}</small><input aria-label="Conflict resolution" value={conflictResolution} onChange={(event) => setConflictResolution(event.target.value)} maxLength={5000} placeholder="Record how this conflict was resolved..." /><button className="secondary" disabled={!!busy || !conflictResolution.trim()} onClick={() => void perform(workflow.workflow_id + ":resolve-conflict", () => api.omegaResolveContextConflict(workflowConflict.conflict_id, conflictResolution.trim()), "Workflow conflict resolved. You can now resume the workflow.")}>Record conflict resolution</button></div>}
          <div className="subheading">Dependency-ordered steps</div>
          {workflow.steps.map((step) => (
            <div className="status-row workflow-step" key={step.step_id}>
              <span><strong>{step.sequence + 1}. {step.title}</strong><small>{step.agent_id} · {step.purpose}</small><small>Depends on: {step.depends_on.length ? step.depends_on.join(", ") : "None"} · Attempts: {step.attempts}/{step.max_attempts}</small>{step.error && <small className="status-bad">{step.error}</small>}{step.result != null && <small>Result: {compact(step.result).slice(0, 360)}</small>}</span>
              <strong className={stateClass(step.state)}>{step.state.toUpperCase()}</strong>
              <details className="mission-contract"><summary>Mission contract · {step.contract.contract_version}</summary><strong>{step.contract.agent_name}</strong><p>{step.contract.mission}</p><p>{step.contract.role_instructions}</p><strong>Required deliverables</strong><ul>{step.contract.deliverables.map((item) => <li key={item}>{item}</li>)}</ul><strong>Acceptance criteria</strong><ul>{step.contract.acceptance_criteria.map((item) => <li key={item}>{item}</li>)}</ul><div className="status-row"><span>Kernel capabilities granted</span><strong>{step.contract.kernel_capabilities_granted.length}</strong></div><div className="status-row"><span>Operator review</span><strong>{step.contract.requires_operator_review ? "Required" : "Not required"}</strong></div></details>
              {step.state === "failed" && <button className="secondary" disabled={!!busy} onClick={() => void perform(`${workflow.workflow_id}:${step.step_id}:retry`, () => api.omegaRetryWorkflowStep(workflow.workflow_id, step.step_id), "Step retry queued.")}>Retry</button>}
              {step.state === "review_pending" && <div className="workflow-review-actions"><textarea aria-label="Independent review findings" value={reviewFeedback} onChange={(event) => setReviewFeedback(event.target.value)} maxLength={5000} placeholder="Optional operator review note or reason for revision..." /><button className="primary" disabled={!!busy} onClick={() => void perform(`${workflow.workflow_id}:${step.step_id}:accept`, () => api.omegaReviewWorkflowStep(workflow.workflow_id, step.step_id, "accepted", reviewFeedback.trim()), "Independent review accepted. The next dependent step is now eligible.")}>Accept independent review</button><button className="secondary" disabled={!!busy || !reviewFeedback.trim()} onClick={() => void perform(`${workflow.workflow_id}:${step.step_id}:revise`, () => api.omegaReviewWorkflowStep(workflow.workflow_id, step.step_id, "needs_revision", reviewFeedback.trim()), "Review rejected for revision. Workflow paused and conflict recorded.")}>Request revision</button></div>}
            </div>
          ))}
          <div className="form-grid workflow-actions">
            {workflow.status === "awaiting_approval" && <button className="primary" disabled={!!busy} onClick={() => void perform(workflow.workflow_id + ":approve", () => api.omegaApproveWorkflow(workflow.workflow_id, "operator"), "Workflow approved.")}>Approve workflow</button>}
            {["queued", "running"].includes(workflow.status) && <button className="primary" disabled={!!busy} onClick={() => void perform(workflow.workflow_id + ":dispatch", () => api.omegaDispatchWorkflow(workflow.workflow_id), "Dependency-ready tasks dispatched to the durable agent queue.")}>Dispatch ready steps</button>}
            {workflow.status === "paused_conflict" && <button className="primary" disabled={!!busy} onClick={() => void perform(workflow.workflow_id + ":resume", () => api.omegaResumeWorkflow(workflow.workflow_id), "Workflow resumed.")}>Resume after conflict resolution</button>}
            {!["completed", "cancelled", "awaiting_approval", "paused_conflict"].includes(workflow.status) && <button className="secondary" disabled={!!busy || !pauseReason.trim()} onClick={() => void perform(workflow.workflow_id + ":pause", () => api.omegaPauseWorkflow(workflow.workflow_id, pauseReason.trim()), "Workflow paused and conflict recorded.")}>Pause for conflict</button>}
            {!["completed", "cancelled"].includes(workflow.status) && <button className="secondary" disabled={!!busy} onClick={() => void perform(workflow.workflow_id + ":cancel", () => api.omegaCancelWorkflow(workflow.workflow_id), "Workflow cancellation requested.")}>Cancel workflow</button>}
            <button className="secondary" disabled={!!busy} onClick={() => void perform(workflow.workflow_id + ":reconcile", () => api.omegaReconcileWorkflow(workflow.workflow_id), "Workflow state reconciled with agent task records.")}>Reconcile status</button>
          </div>
        </article>
        );
      })}
      <div className="subheading">Conflict pause reason</div>
      <input value={pauseReason} onChange={(event) => setPauseReason(event.target.value)} maxLength={5000} placeholder="Describe the conflict that requires work to stop..." />
      <details>
        <summary>Registered agent directory · {agents.length} roles</summary>
        <div className="table-wrap"><table><thead><tr><th>Agent</th><th>Domain</th><th>Mission</th><th>Reports to</th></tr></thead><tbody>
          {agents.map((agent) => <tr key={agent.agent_id}><td><strong>{agent.agent_id}</strong><small>{agent.name}</small></td><td>{agent.domain}</td><td>{agent.mission}</td><td>{agent.reports_to}</td></tr>)}
        </tbody></table></div>
      </details>
      <p className="muted">High-risk workflows remain blocked until an explicit approval. Conflict-paused workflows cannot resume until the corresponding OMEGA conflict is resolved. Running handlers are fenced for cancellation at their completion boundary; the system does not claim hard process termination.</p>
    </section>
  );
}
