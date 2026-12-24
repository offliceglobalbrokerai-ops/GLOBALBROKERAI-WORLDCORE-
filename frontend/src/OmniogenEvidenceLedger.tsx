import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";

type Receipt = {
  sequence: number;
  receipt_id: string;
  occurred_at: string;
  mission_id: string;
  event_type: string;
  actor_id: string;
  details: Record<string, unknown>;
  previous_hash: string;
  receipt_hash: string;
};

type Verification = {
  valid: boolean;
  checked: number;
  head_hash?: string;
  broken_at?: number;
  reason?: string | null;
};

export default function OmniogenEvidenceLedger() {
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [verification, setVerification] = useState<Verification | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [eventFilter, setEventFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(100);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const result = await api.executionEvidence(limit);
      setReceipts(result.receipts);
      setVerification(result.verification);
    } catch (reason) {
      setReceipts([]);
      setVerification(null);
      setError(reason instanceof Error ? reason.message : "Evidence ledger is unavailable.");
    } finally {
      setBusy(false);
    }
  }, [limit]);

  useEffect(() => { void refresh(); }, [refresh]);

  function exportEvidence() {
    const payload = JSON.stringify({
      exported_at: new Date().toISOString(),
      verification,
      receipts
    }, null, 2);
    const blob = new Blob([payload], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `omniogen-evidence-${new Date().toISOString().replace(/[:.]/g, "-")}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  const eventTypes = useMemo(
    () => Array.from(new Set(receipts.map((item) => item.event_type))).sort(),
    [receipts]
  );
  const visibleReceipts = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return receipts.filter((item) => {
      if (eventFilter !== "all" && item.event_type !== eventFilter) return false;
      if (!normalizedQuery) return true;
      return [
        item.mission_id,
        item.event_type,
        item.actor_id,
        item.receipt_hash,
        item.receipt_id,
        JSON.stringify(item.details)
      ].some((value) => value.toLowerCase().includes(normalizedQuery));
    });
  }, [eventFilter, query, receipts]);

  return <section className="omni-detail" aria-label="OMNIOGEN execution evidence ledger">
    <div className="omni-tag">09 / PROOF-CARRYING EXECUTION</div>
    <h3>Execution Evidence Ledger</h3>
    <p>Každé vytvoření kontraktu, povolení, zamítnutí a odvolání vytváří navázaný záznam. Řetězec lze ověřit lokálně bez externí služby.</p>

    <div className="omni-row">
      <span>Integrita řetězce</span>
      <strong>{verification ? (verification.valid ? "VALID" : "INTEGRITY ERROR") : "NOT VERIFIED"}</strong>
    </div>
    <div className="omni-row"><span>Ověřené záznamy</span><strong>{verification?.checked ?? "—"}</strong></div>
    <div className="omni-row"><span>Načtené záznamy</span><strong>{receipts.length}</strong></div>
    {verification?.head_hash && <div className="omni-row"><span>Aktuální hash</span><strong title={verification.head_hash}>{verification.head_hash.slice(0, 20)}…</strong></div>}
    {verification && !verification.valid && <div className="omni-alert" role="alert">Narušení řetězce u záznamu {verification.broken_at ?? "?"}: {verification.reason}</div>}
    {error && <div className="omni-alert" role="alert">{error}</div>}

    <div className="omni-grid">
      <label className="omni-field">Počet posledních záznamů
        <select value={limit} onChange={(event) => setLimit(Number(event.target.value))}>
          <option value={25}>25</option>
          <option value={100}>100</option>
          <option value={250}>250</option>
          <option value={500}>500</option>
        </select>
      </label>
      <label className="omni-field">Filtrovat událost
        <select value={eventFilter} onChange={(event) => setEventFilter(event.target.value)}>
          <option value="all">Všechny události</option>
          {eventTypes.map((eventType) => <option key={eventType} value={eventType}>{eventType}</option>)}
        </select>
      </label>
      <label className="omni-field">Hledat v evidenci
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="ID kontraktu, aktér, hash…" />
      </label>
    </div>
    <div className="omni-row"><span>Zobrazené záznamy</span><strong>{visibleReceipts.length} / {receipts.length}</strong></div>
    <button className="omni-action" type="button" disabled={busy} onClick={() => void refresh()}>
      {busy ? "Ověřuji…" : "Obnovit a ověřit celý řetězec"}
    </button>
    <button className="omni-button" type="button" disabled={busy || receipts.length === 0} onClick={exportEvidence}>Exportovat JSON důkazů</button>

    <div className="omni-contract">
      {visibleReceipts.length === 0 && <p>{receipts.length === 0 ? "Zatím nejsou zaznamenány žádné události." : "Filtru neodpovídají žádné záznamy."}</p>}
      {visibleReceipts.map((item) => <details className="omni-evidence-item" key={item.receipt_id}>
        <summary className="omni-row">
          <span>#{item.sequence} · {item.event_type}<br />{new Date(item.occurred_at).toLocaleString()}</span>
          <strong title={item.receipt_hash}>{item.receipt_hash.slice(0, 14)}…</strong>
        </summary>
        <div className="omni-evidence-detail">
          <div className="omni-row"><span>Aktér</span><strong>{item.actor_id}</strong></div>
          <div className="omni-row"><span>ID kontraktu</span><strong>{item.mission_id}</strong></div>
          <div className="omni-row"><span>ID potvrzení</span><strong>{item.receipt_id}</strong></div>
          <div className="omni-row"><span>Předchozí hash</span><strong title={item.previous_hash}>{item.previous_hash}</strong></div>
          <div className="omni-row"><span>Hash záznamu</span><strong title={item.receipt_hash}>{item.receipt_hash}</strong></div>
          <p className="omni-note">Detail události</p>
          <pre className="omni-evidence-json">{JSON.stringify(item.details, null, 2)}</pre>
        </div>
      </details>)}
    </div>
    <p className="omni-note">SHA-256 hash chain detekuje změny v řetězci; sám o sobě nezaručuje odolnost proti útočníkovi s možností přepsat celou databázi. Digitální podpisy, externí kotvení a tenant izolace zůstávají další bezpečnostní vrstvy.</p>
  </section>;
}
