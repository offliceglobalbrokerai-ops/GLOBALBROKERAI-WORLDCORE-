import { useCallback, useEffect, useState } from "react";
import { api, type OrchestratorSubfunction, type OrchestratorSubfunctionSummary } from "./api";

const areas = [
  ["ORC-01", "Příjem požadavků"],
  ["ORC-02", "Porozumění a kontext"],
  ["ORC-03", "Plánování a rozklad"],
  ["ORC-04", "Směrování a výběr"],
  ["ORC-05", "Správa kontextu a paměti"],
  ["ORC-06", "Řízení provádění"],
  ["ORC-07", "Kvalita a validace"],
  ["ORC-08", "Spolehlivost a obnova"],
  ["ORC-09", "Bezpečnost a governance"],
  ["ORC-10", "Monitoring a optimalizace"],
];

export default function OrchestratorPanel() {
  const [summary, setSummary] = useState<OrchestratorSubfunctionSummary | null>(null);
  const [items, setItems] = useState<OrchestratorSubfunction[]>([]);
  const [area, setArea] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const pageSize = 25;

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [overview, page] = await Promise.all([
        api.orchestratorSubfunctionSummary(),
        api.orchestratorSubfunctions({ area_id: area || undefined, status: status || undefined, limit: pageSize, offset }),
      ]);
      setSummary(overview);
      setItems(page.items);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Orchestrator catalogue unavailable");
    } finally {
      setLoading(false);
    }
  }, [area, status, offset]);

  useEffect(() => { void refresh(); }, [refresh]);

  const totalVisible = area || status
    ? (summary?.by_status[status] ?? 0)
    : (summary?.total ?? 0);
  const pageNumber = Math.floor(offset / pageSize) + 1;
  const pageCount = Math.max(1, Math.ceil((area ? 100 : status ? totalVisible : summary?.total ?? 0) / pageSize));

  return (
    <section className="panel orchestrator-catalogue">
      <div className="panel-heading">
        <div><p className="eyebrow">AI ORCHESTRATOR 001</p><h2>Registr podfunkcí</h2></div>
        <span className="tag">{summary?.total ?? "—"} PODFUNKCÍ</span>
      </div>
      <p className="muted">Centrální katalog, evidence implementace, testů a ověřených závislostí.</p>
      {summary && <div className="intel-counters">
        <article className="metric"><span>Celkem v katalogu</span><strong>{summary.total}</strong></article>
        <article className="metric"><span>Domény</span><strong>{summary.areas}</strong></article>
        <article className="metric"><span>Ověřeno</span><strong>{summary.by_status.verified ?? 0}</strong></article>
        <article className="metric"><span>Plánováno</span><strong>{summary.by_status.planned ?? 0}</strong></article>
      </div>}
      {error && <p className="alert" role="alert">{error}</p>}
      <div className="orchestrator-filters">
        <label>Doména
          <select value={area} onChange={(event) => { setArea(event.target.value); setOffset(0); }}>
            <option value="">Všechny domény</option>
            {areas.map(([id, label]) => <option value={id} key={id}>{id} · {label}</option>)}
          </select>
        </label>
        <label>Stav
          <select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
            <option value="">Všechny stavy</option>
            <option value="planned">Plánováno</option>
            <option value="in_progress">Rozpracováno</option>
            <option value="implemented">Implementováno</option>
            <option value="verified">Ověřeno</option>
            <option value="blocked">Blokováno</option>
          </select>
        </label>
      </div>
      {loading ? <p className="muted">Načítám registr podfunkcí…</p> : items.length === 0 ? <p className="empty">Pro zvolený filtr nebyly nalezeny žádné podfunkce.</p> : (
        <div className="orchestrator-list">
          {items.map((item) => <article className="orchestrator-item" key={item.subfunction_id}>
            <div className="orchestrator-item-top"><strong>{item.subfunction_id}</strong><span className={"state state-" + item.status}>{item.status}</span></div>
            <h3>{item.name}</h3>
            <p>{item.description}</p>
            <small>Oprávnění: {item.required_permissions.join(", ") || "Nespecifikováno"} · Verze {item.version}</small>
            {item.implementation_ref && <small>Implementace: {item.implementation_ref}</small>}
            {item.test_ref && <small>Test: {item.test_ref}</small>}
          </article>)}
        </div>
      )}
      <div className="orchestrator-pagination">
        <button className="secondary" disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Předchozí</button>
        <span className="muted">Strana {pageNumber} / {pageCount}</span>
        <button className="secondary" disabled={loading || items.length < pageSize || (Boolean(area) && offset >= 75)} onClick={() => setOffset(offset + pageSize)}>Další</button>
      </div>
      <p className="hint">Záznam v katalogu není důkazem hotové funkce. Pro stav „ověřeno“ musí existovat implementace i testovací důkaz.</p>
    </section>
  );
}
