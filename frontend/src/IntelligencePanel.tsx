import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type IntelligenceRecord, type IntelligenceAgent, type IntelligenceApproval, type IntelligenceEvent } from "./api";

export default function IntelligencePanel() {
  const [records, setRecords] = useState<IntelligenceRecord[]>([]);
  const [agents, setAgents] = useState<IntelligenceAgent[]>([]);
  const [approvals, setApprovals] = useState<IntelligenceApproval[]>([]);
  const [events, setEvents] = useState<IntelligenceEvent[]>([]);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("company");
  const [tags, setTags] = useState("");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [r, a, p, e] = await Promise.all([
        api.intelligenceRecords(), api.intelligenceAgents(),
        api.intelligenceApprovals(), api.intelligenceEvents()
      ]);
      setRecords(r.records); setAgents(a.agents); setApprovals(p.approvals); setEvents(e.events);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Intelligence services unavailable");
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function addRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api.createIntelligenceRecord({
        kind, name: name.trim(), source: "worldcore-ide",
        attributes: { tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean) }
      });
      setName(""); setTags(""); await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Record creation failed");
    } finally { setBusy(false); }
  }

  async function decide(id: string, decision: "approved" | "rejected") {
    setBusy(true);
    try {
      await api.decideIntelligenceApproval(id, { decision, decided_by: "worldcore-ide" });
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Approval decision failed");
    } finally { setBusy(false); }
  }

  const visibleRecords = records.filter((record) =>
    [record.name, record.kind, record.description].join(" ").toLowerCase().includes(query.toLowerCase())
  );

  return (
    <section className="panel intelligence-panel">
      <div className="panel-heading"><div><p className="eyebrow">WORLDCORE INTELLIGENCE</p><h2>Global intelligence services</h2></div><button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button></div>
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="intel-counters">
        <article className="metric"><span>Data records</span><strong>{records.length}</strong></article>
        <article className="metric"><span>Agent profiles</span><strong>{agents.length}</strong></article>
        <article className="metric"><span>Pending approvals</span><strong>{approvals.filter((item) => item.status === "pending").length}</strong></article>
        <article className="metric"><span>Monitor events</span><strong>{events.length}</strong></article>
      </div>
      <div className="intel-grid">
        <div className="intel-block">
          <h3>DATA CORE · DISCOVERY</h3>
          <form onSubmit={addRecord}>
            <label htmlFor="intel-name">New record</label>
            <input id="intel-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="Company, supplier, tender..." required maxLength={300}/>
            <div className="field-row">
              <div><label htmlFor="intel-kind">Type</label><select id="intel-kind" value={kind} onChange={(event) => setKind(event.target.value)}>{["company","supplier","investor","customer","product","tender","patent","opportunity","person"].map((item) => <option key={item}>{item}</option>)}</select></div>
              <div><label htmlFor="intel-tags">Tags</label><input id="intel-tags" value={tags} onChange={(event) => setTags(event.target.value)} placeholder="robotics, energy"/></div>
            </div>
            <button className="primary" disabled={busy || !name.trim()}>Add data record</button>
          </form>
          <label htmlFor="intel-search">Search records</label>
          <input id="intel-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Filter by name or type"/>
          <div className="intel-list">{visibleRecords.slice(0, 8).map((record) => <div className="list-row" key={record.record_id}><strong>{record.name}</strong><span>{record.kind} · {record.source}</span></div>)}{visibleRecords.length === 0 && <p className="empty">No records found.</p>}</div>
        </div>
        <div className="intel-block">
          <h3>AI AGENT NETWORK · METADATA ONLY</h3>
          {agents.length ? agents.map((agent) => <div className="list-row" key={agent.agent_id}><strong>{agent.name}</strong><span>{agent.enabled ? "enabled" : "disabled"} · {agent.capabilities.join(", ")}</span></div>) : <p className="empty">No agent profiles registered. Profiles do not execute code.</p>}
          <h3>APPROVAL CENTER</h3>
          {approvals.filter((item) => item.status === "pending").slice(0, 5).map((item) => <div className="approval-row" key={item.approval_id}><div><strong>{item.action}</strong><small>Requested by {item.requested_by}</small></div><div className="approval-actions"><button className="text-button" disabled={busy} onClick={() => void decide(item.approval_id, "approved")}>Approve</button><button className="text-button" disabled={busy} onClick={() => void decide(item.approval_id, "rejected")}>Reject</button></div></div>)}
          {approvals.every((item) => item.status !== "pending") && <p className="empty">No pending approvals.</p>}
          <h3>GLOBAL MONITORING</h3>
          {events.slice(0, 5).map((event) => <div className="list-row" key={event.event_id}><strong>{event.event_type}</strong><span>{event.subject}</span></div>)}
          {events.length === 0 && <p className="empty">No monitoring events recorded.</p>}
        </div>
      </div>
      <p className="hint">Matching and graph APIs are available; agent profiles remain metadata-only and approvals do not execute actions automatically.</p>
    </section>
  );
}
