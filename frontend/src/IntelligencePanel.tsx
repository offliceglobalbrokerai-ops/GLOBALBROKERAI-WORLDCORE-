import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  api,
  type IntelligenceRecord,
  type IntelligenceAgent,
  type IntelligenceApproval,
  type IntelligenceEvent,
  type IntelligenceSource,
  type IntelligenceLink,
  type IntelligenceMatch,
  type IntelligenceImport,
} from "./api";

export default function IntelligencePanel() {
  const [records, setRecords] = useState<IntelligenceRecord[]>([]);
  const [agents, setAgents] = useState<IntelligenceAgent[]>([]);
  const [approvals, setApprovals] = useState<IntelligenceApproval[]>([]);
  const [events, setEvents] = useState<IntelligenceEvent[]>([]);
  const [sources, setSources] = useState<IntelligenceSource[]>([]);
  const [imports, setImports] = useState<IntelligenceImport[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<IntelligenceRecord | null>(null);
  const [links, setLinks] = useState<IntelligenceLink[]>([]);
  const [matches, setMatches] = useState<IntelligenceMatch[]>([]);
  const [matchesLoaded, setMatchesLoaded] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState("");
  const [sourceRecord, setSourceRecord] = useState("");
  const [targetRecord, setTargetRecord] = useState("");
  const [relation, setRelation] = useState("related_to");
  const [sourceId, setSourceId] = useState("local-csv-import");
  const [csvText, setCsvText] = useState("kind,name,description,tags\ncompany,Example Company,Description,technology");
  const [consent, setConsent] = useState(false);
  const [importMessage, setImportMessage] = useState("");
  const [name, setName] = useState("");
  const [kind, setKind] = useState("company");
  const [tags, setTags] = useState("");
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<IntelligenceRecord[] | null>(null);
  const [agentId, setAgentId] = useState("");
  const [agentName, setAgentName] = useState("");
  const [agentPurpose, setAgentPurpose] = useState("");
  const [agentCapabilities, setAgentCapabilities] = useState("search,monitor");
  const [approvalAction, setApprovalAction] = useState("");
  const [approvalPayload, setApprovalPayload] = useState("{}");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [r, a, p, e, sourceData, linkData, argumentsData] = await Promise.all([
        api.intelligenceRecords(),
        api.intelligenceAgents(),
        api.intelligenceApprovals(),
        api.intelligenceEvents(),
        api.intelligenceSources(),
        api.intelligenceLinks(),
        api.intelligenceImports(),
      ]);
      setRecords(r.records);
      setAgents(a.agents);
      setApprovals(p.approvals);
      setEvents(e.events);
      setSources(sourceData.sources);
      setLinks(linkData.links);
      setImports(argumentsData.imports);
      setError("");
      setSelectedRecord((current) => current || r.records[0]?.record_id || "");
      setSourceRecord((current) => current || r.records[0]?.record_id || "");
      setTargetRecord((current) => current || r.records[1]?.record_id || "");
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
      const created = await api.createIntelligenceRecord({
        kind,
        name: name.trim(),
        source: "worldcore-ide",
        attributes: { tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean) },
      });
      setName("");
      setTags("");
      setSelectedRecord(created.record_id);
      setSelectedDetail(created);
      setMatches([]);
      setMatchesLoaded(false);
      setSourceRecord(created.record_id);
      setSearchResults(null);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Record creation failed");
    } finally { setBusy(false); }
  }

  async function searchRecords(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim()) {
      setSearchResults(null);
      return;
    }
    setBusy(true);
    try {
      const result = await api.discoverIntelligence(query.trim());
      setSearchResults(result.results);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Discovery failed");
    } finally { setBusy(false); }
  }

  async function showMatches(recordId: string) {
    setSelectedRecord(recordId);
    setMatches([]);
    setMatchesLoaded(false);
    setSelectedDetail(null);
    setBusy(true);
    try {
      const [result, detail] = await Promise.all([
        api.matchIntelligenceRecord(recordId),
        api.intelligenceRecord(recordId),
      ]);
      setMatches(result.matches);
      setMatchesLoaded(true);
      setSelectedDetail(detail);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Record detail or matching failed");
    } finally { setBusy(false); }
  }

  async function createLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sourceRecord || !targetRecord || sourceRecord === targetRecord || !relation.trim()) return;
    setBusy(true);
    try {
      await api.createIntelligenceLink({
        source_id: sourceRecord,
        target_id: targetRecord,
        relation: relation.trim(),
      });
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Graph link creation failed");
    } finally { setBusy(false); }
  }

  async function addAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!agentId.trim() || !agentName.trim()) return;
    setBusy(true);
    try {
      await api.registerIntelligenceAgent({
        agent_id: agentId.trim(),
        name: agentName.trim(),
        purpose: agentPurpose.trim(),
        capabilities: agentCapabilities.split(",").map((item) => item.trim()).filter(Boolean),
      });
      setAgentId("");
      setAgentName("");
      setAgentPurpose("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Agent registration failed");
    } finally { setBusy(false); }
  }

  async function toggleAgent(agent: IntelligenceAgent) {
    setBusy(true);
    try {
      await api.setIntelligenceAgentEnabled(agent.agent_id, !agent.enabled);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Agent state update failed");
    } finally { setBusy(false); }
  }

  async function importCsv(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!consent || !sourceId.trim() || !csvText.trim()) return;
    setBusy(true);
    try {
      const result = await api.importIntelligenceCsv({
        source_id: sourceId.trim(),
        csv_text: csvText,
        consent_confirmed: consent,
      });
      setImportMessage("Imported " + result.imported_count + " records; " + result.skipped_duplicates + " duplicates skipped from " + result.source_id + ".");
      setConsent(false);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "CSV import failed");
    } finally { setBusy(false); }
  }

  async function exportCsv() {
    setBusy(true);
    try {
      const blob = await api.exportIntelligenceCsv();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "worldcore-intelligence.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "CSV export failed");
    } finally { setBusy(false); }
  }

  async function requestApproval(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!approvalAction.trim()) return;
    setBusy(true);
    try {
      const parsed: unknown = JSON.parse(approvalPayload);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("Approval payload must be a JSON object.");
      }
      await api.requestIntelligenceApproval({
        action: approvalAction.trim(),
        payload: parsed as Record<string, unknown>,
        requested_by: "worldcore-ide",
      });
      setApprovalAction("");
      setApprovalPayload("{}");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Approval request failed");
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

  const visibleRecords = searchResults ?? records;

  return (
    <section className="panel intelligence-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">WORLDCORE INTELLIGENCE</p><h2>Knowledge and data center</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={busy}>Refresh</button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="intel-counters">
        <article className="metric"><span>Personal records</span><strong>{records.length}</strong></article>
        <article className="metric"><span>Agent profiles</span><strong>{agents.length}</strong></article>
        <article className="metric"><span>Pending approvals</span><strong>{approvals.filter((item) => item.status === "pending").length}</strong></article>
        <article className="metric"><span>Knowledge links</span><strong>{links.length}</strong></article>
      </div>

      <div className="intel-grid">
        <div className="intel-block">
          <h3>DATA CORE · DISCOVERY</h3>
          <form onSubmit={addRecord}>
            <label htmlFor="intel-name">New personal record</label>
            <input id="intel-name" value={name} onChange={(event) => setName(event.target.value)} placeholder="Company, supplier, tender..." required maxLength={300}/>
            <div className="field-row">
              <div><label htmlFor="intel-kind">Type</label><select id="intel-kind" value={kind} onChange={(event) => setKind(event.target.value)}>{["company","supplier","investor","customer","product","tender","patent","opportunity","person"].map((item) => <option key={item}>{item}</option>)}</select></div>
              <div><label htmlFor="intel-tags">Tags (comma separated)</label><input id="intel-tags" value={tags} onChange={(event) => setTags(event.target.value)} placeholder="robotics, energy"/></div>
            </div>
            <button className="primary" disabled={busy || !name.trim()}>Add data record</button>
          </form>

          <form className="intel-search-form" onSubmit={searchRecords}>
            <label htmlFor="intel-search">Search personal records</label>
            <div className="intel-inline"><input id="intel-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name, type or description"/><button className="secondary" disabled={busy || !query.trim()}>Search</button></div>
            {searchResults && <button className="text-button" type="button" onClick={() => setSearchResults(null)}>Show all records</button>}
          </form>
          <div className="intel-list">
            {visibleRecords.slice(0, 30).map((record) => (
              <div className={"list-row intel-record-row" + (selectedRecord === record.record_id ? " active" : "")} key={record.record_id}>
                <button className="intel-record-select" type="button" onClick={() => void showMatches(record.record_id)} disabled={busy}>
                  <strong>{record.name}</strong><span>{record.kind} · {record.source}</span>
                </button>
                <small>{record.record_id.slice(0, 8)}</small>
              </div>
            ))}
            {visibleRecords.length === 0 && <p className="empty">No records found.</p>}
          </div>

          <h3>KNOWLEDGE GRAPH · LINK RECORDS</h3>
          <form onSubmit={createLink}>
            <label htmlFor="intel-link-source">From record</label>
            <select id="intel-link-source" value={sourceRecord} onChange={(event) => setSourceRecord(event.target.value)} required>
              <option value="">Select record</option>{records.map((record) => <option key={record.record_id} value={record.record_id}>{record.name}</option>)}
            </select>
            <label htmlFor="intel-link-target">To record</label>
            <select id="intel-link-target" value={targetRecord} onChange={(event) => setTargetRecord(event.target.value)} required>
              <option value="">Select record</option>{records.map((record) => <option key={record.record_id} value={record.record_id}>{record.name}</option>)}
            </select>
            <label htmlFor="intel-link-relation">Relationship</label>
            <input id="intel-link-relation" value={relation} onChange={(event) => setRelation(event.target.value)} maxLength={100} required/>
            <button className="primary" disabled={busy || !sourceRecord || !targetRecord || sourceRecord === targetRecord}>Create graph link</button>
          </form>
          <div className="intel-list">
            {links.slice(0, 8).map((link, index) => {
              const source = records.find((item) => item.record_id === link.source_id);
              const target = records.find((item) => item.record_id === link.target_id);
              return <div className="list-row" key={link.source_id + link.target_id + index}><strong>{source?.name ?? link.source_id.slice(0, 8)} → {target?.name ?? link.target_id.slice(0, 8)}</strong><span>{link.relation}</span></div>;
            })}
            {links.length === 0 && <p className="empty">No graph relationships created.</p>}
          </div>
          <h3>SELECTED RECORD · DETAILS</h3>
          {selectedDetail ? (
            <div className="intel-detail">
              <strong>{selectedDetail.name}</strong>
              <span>{selectedDetail.kind} · {selectedDetail.source}</span>
              <p>{selectedDetail.description || "No description provided."}</p>
              <small>Reference: {selectedDetail.record_id}</small>
              <pre>{JSON.stringify(selectedDetail.attributes, null, 2)}</pre>
            </div>
          ) : <p className="empty">Select a record to inspect its details.</p>}
          <h3>RELATED RECORDS · MATCHING</h3>
          {selectedRecord && <p className="hint">Selected record: {records.find((item) => item.record_id === selectedRecord)?.name ?? selectedRecord}</p>}
          {matches.map((match) => <div className="list-row" key={match.record.record_id}><strong>{match.record.name}</strong><span>{Math.round(match.score * 100)}% · {match.matched_terms.join(", ")}</span></div>)}
          {selectedRecord && matchesLoaded && matches.length === 0 && <p className="empty">No related records found for this record.</p>}
          {selectedRecord && !matchesLoaded && <p className="empty">Select a record to load matching results.</p>}
        </div>

        <div className="intel-block">
          <h3>LOCAL CSV DATA EXCHANGE</h3>
          <div className="source-tools">
            <form onSubmit={importCsv}>
              <label htmlFor="intel-source">Source identifier</label>
              <input id="intel-source" value={sourceId} onChange={(event) => setSourceId(event.target.value)} maxLength={200} required/>
              <label htmlFor="intel-csv">CSV content (kind,name,description,tags)</label>
              <textarea id="intel-csv" value={csvText} onChange={(event) => setCsvText(event.target.value)} rows={4} maxLength={1000000} required/>
              <label className="consent-line"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)}/> I confirm I have the right to import this data.</label>
              <button className="primary" disabled={busy || !consent || !csvText.trim()}>Import CSV</button>
            </form>
            <div className="source-summary"><span>{sources.length} personal sources registered</span><button className="secondary" type="button" onClick={() => void exportCsv()} disabled={busy}>Export CSV</button></div>
            {importMessage && <p className="hint" role="status">{importMessage}</p>}
            <div className="intel-import-history">
              <strong>Recent import history</strong>
              {imports.slice(0, 8).map((item) => (
                <div className="list-row" key={item.import_id}>
                  <span>{item.source_id} · {item.row_count} records · {item.status}</span>
                  <small>{new Date(item.imported_at).toLocaleString()}</small>
                </div>
              ))}
              {imports.length === 0 && <p className="empty">No imports recorded.</p>}
            </div>
          </div>

          <h3>AI AGENT NETWORK · CONTROL</h3>
          <form onSubmit={addAgent}>
            <label htmlFor="intel-agent-id">Agent ID</label>
            <input id="intel-agent-id" value={agentId} onChange={(event) => setAgentId(event.target.value)} placeholder="market-research" maxLength={100} required/>
            <label htmlFor="intel-agent-name">Agent name</label>
            <input id="intel-agent-name" value={agentName} onChange={(event) => setAgentName(event.target.value)} placeholder="Market Research" maxLength={200} required/>
            <label htmlFor="intel-agent-purpose">Purpose</label>
            <input id="intel-agent-purpose" value={agentPurpose} onChange={(event) => setAgentPurpose(event.target.value)} placeholder="Describe the agent's role" maxLength={2000}/>
            <label htmlFor="intel-agent-capabilities">Capabilities (comma separated)</label>
            <input id="intel-agent-capabilities" value={agentCapabilities} onChange={(event) => setAgentCapabilities(event.target.value)} maxLength={1000}/>
            <button className="primary" disabled={busy || !agentId.trim() || !agentName.trim()}>Register agent profile</button>
          </form>
          {agents.length ? agents.map((agent) => (
            <div className="list-row intel-agent-row" key={agent.agent_id}>
              <div><strong>{agent.name}</strong><span>{agent.enabled ? "Enabled" : "Disabled"} · {agent.capabilities.join(", ")}</span></div>
              <button className="text-button" disabled={busy} onClick={() => void toggleAgent(agent)}>{agent.enabled ? "Disable" : "Enable"}</button>
            </div>
          )) : <p className="empty">No agent profiles registered. Profiles store metadata and do not execute code.</p>}

          <h3>APPROVAL CENTER</h3>
          <form onSubmit={requestApproval}>
            <label htmlFor="intel-approval-action">Request an approval</label>
            <input id="intel-approval-action" value={approvalAction} onChange={(event) => setApprovalAction(event.target.value)} placeholder="publish_offer, export_data..." maxLength={200} required/>
            <label htmlFor="intel-approval-payload">Action details (JSON object)</label>
            <textarea id="intel-approval-payload" value={approvalPayload} onChange={(event) => setApprovalPayload(event.target.value)} rows={3} maxLength={20000} required/>
            <button className="primary" disabled={busy || !approvalAction.trim()}>Submit for approval</button>
          </form>
          {approvals.length === 0 && <p className="empty">No approval requests yet.</p>}
          {approvals.slice(0, 20).map((item) => (
            <div className="approval-row" key={item.approval_id}>
              <div>
                <strong>{item.action}</strong>
                <small>Requested by {item.requested_by} · {item.status}</small>
              </div>
              {item.status === "pending" ? (
                <div className="approval-actions">
                  <button className="text-button" disabled={busy} onClick={() => void decide(item.approval_id, "approved")}>Approve</button>
                  <button className="text-button" disabled={busy} onClick={() => void decide(item.approval_id, "rejected")}>Reject</button>
                </div>
              ) : <span className="tag">{item.status.toUpperCase()}</span>}
            </div>
          ))}

          <h3>PERSONAL AUDIT HISTORY</h3>
          {events.slice(0, 8).map((event) => <div className="list-row" key={event.event_id}><strong>{event.event_type}</strong><span>{event.subject}</span></div>)}
          {events.length === 0 && <p className="empty">No monitoring events recorded.</p>}
        </div>
      </div>
      <p className="hint">All Intelligence data is scoped to the signed-in account. Agent profiles are metadata only; enabling a profile does not start code execution. Approval decisions are recorded and do not execute the approved action.</p>
    </section>
  );
}
