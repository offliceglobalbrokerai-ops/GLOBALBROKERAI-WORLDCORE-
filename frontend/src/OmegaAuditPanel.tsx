import { useCallback, useEffect, useState } from "react";
import { api, type OmegaAuditHistory, type OmegaAuditIntegrity } from "./api";

function pretty(value: unknown): string {
  if (typeof value === "string") return value;
  try { return JSON.stringify(value); } catch { return String(value); }
}

export default function OmegaAuditPanel() {
  const [history, setHistory] = useState<OmegaAuditHistory | null>(null);
  const [integrity, setIntegrity] = useState<OmegaAuditIntegrity | null>(null);
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [nextHistory, nextIntegrity] = await Promise.all([
        api.omegaAuditHistory({ limit: 250, action: action.trim(), actor: actor.trim(), search: search.trim() }),
        api.omegaAuditIntegrity(),
      ]);
      setHistory(nextHistory);
      setIntegrity(nextIntegrity);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Audit history unavailable");
    } finally {
      setLoading(false);
    }
  }, [action, actor, search]);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <section className="panel omega-audit-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">TRACEABILITY · INTEGRITY · HISTORY</p><h2>OMEGA audit &amp; history</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading}>Refresh history</button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="status-list">
        <div className="status-row"><span>Hash-chain integrity</span><strong className={integrity?.ok ? "status-good" : "status-bad"}>{integrity ? integrity.ok ? "VALID" : "INVALID" : "CHECKING"}</strong></div>
        <div className="status-row"><span>Verified audit entries</span><strong>{integrity?.entries ?? "—"}</strong></div>
        <div className="status-row"><span>Invalid sequence</span><strong>{integrity?.invalid_sequence ?? "—"}</strong></div>
        <div className="status-row"><span>Integrity result</span><strong>{integrity?.reason ?? (integrity?.ok ? "No integrity errors" : "Not checked")}</strong></div>
      </div>
      <p className="muted">Audit records are read from the kernel's append-only, hash-linked journal. This panel is read-only and does not edit or delete historical records.</p>
      <div className="subheading">History filters</div>
      <div className="form-grid">
        <label>Action contains<input value={action} onChange={(event) => setAction(event.target.value)} maxLength={160} placeholder="e.g. kernel.module.enabled" /></label>
        <label>Actor contains<input value={actor} onChange={(event) => setActor(event.target.value)} maxLength={128} placeholder="e.g. omega" /></label>
        <label>Search all visible fields<input value={search} onChange={(event) => setSearch(event.target.value)} maxLength={300} placeholder="Module, event ID, decision..." /></label>
      </div>
      <button className="secondary" onClick={() => void refresh()} disabled={loading}>{loading ? "Loading..." : "Apply filters"}</button>
      {history && <>
        <div className="subheading">Kernel audit journal · {history.audit_entries.length}</div>
        {history.audit_entries.length ? <div className="table-wrap"><table><thead><tr><th>Sequence / time</th><th>Action</th><th>Actor</th><th>Event ID</th><th>Hash</th></tr></thead><tbody>
          {history.audit_entries.map((entry) => <tr key={entry.event_id}>
            <td><strong>#{entry.sequence}</strong><small>{entry.occurred_at}</small></td>
            <td>{entry.action}<small>{pretty(entry.payload)}</small></td>
            <td>{entry.actor_id}</td>
            <td>{entry.event_id}</td>
            <td><small>{entry.entry_hash.slice(0, 20)}…</small></td>
          </tr>)}
        </tbody></table></div> : <p className="muted">No matching kernel audit entries.</p>}
        <div className="subheading">Event timeline · {history.events.length}</div>
        {history.events.length ? <div className="table-wrap"><table><thead><tr><th>Time</th><th>Event</th><th>Payload</th></tr></thead><tbody>
          {history.events.map((event) => <tr key={event.event_id}><td>{event.occurred_at}</td><td><strong>{event.name}</strong><small>{event.event_id}</small></td><td>{pretty(event.payload)}</td></tr>)}
        </tbody></table></div> : <p className="muted">No matching events.</p>}
        <div className="subheading">OMEGA decision history · {history.decisions.length}</div>
        {history.decisions.length ? <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Decision</th><th>Actor / time</th></tr></thead><tbody>
          {history.decisions.map((row, index) => <tr key={String(row.decision_id ?? index)}><td>{pretty(row.subject)}</td><td>{pretty(row.decision)}<small>{pretty(row.rationale)}</small></td><td>{pretty(row.actor)}<small>{pretty(row.created_at)}</small></td></tr>)}
        </tbody></table></div> : <p className="muted">No matching decisions.</p>}
        <div className="subheading">Agent review history · {history.agent_reviews.length}</div>
        {history.agent_reviews.length ? <div className="table-wrap"><table><thead><tr><th>Task / agent</th><th>Outcome</th><th>Reviewer / time</th></tr></thead><tbody>
          {history.agent_reviews.map((row, index) => <tr key={String(row.review_id ?? index)}><td>{pretty(row.task_id)}<small>{pretty(row.agent_id)}</small></td><td>{pretty(row.outcome)}<small>{pretty(row.findings)}</small></td><td>{pretty(row.reviewer)}<small>{pretty(row.created_at)}</small></td></tr>)}
        </tbody></table></div> : <p className="muted">No matching agent reviews.</p>}
        <div className="subheading">Conflict history · {history.conflicts.length}</div>
        {history.conflicts.length ? <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Severity / status</th><th>Resolution</th></tr></thead><tbody>
          {history.conflicts.map((row, index) => <tr key={String(row.conflict_id ?? index)}><td>{pretty(row.subject)}<small>{pretty(row.description)}</small></td><td>{pretty(row.severity)} · {pretty(row.status)}</td><td>{pretty(row.resolution ?? "—")}</td></tr>)}
        </tbody></table></div> : <p className="muted">No matching conflicts.</p>}
      </>}
      <p className="muted">Source: kernel audit log + kernel event journal + OMEGA context store. The endpoint returns at most 250 recent records per source; this is not yet a full archival export.</p>
    </section>
  );
}
