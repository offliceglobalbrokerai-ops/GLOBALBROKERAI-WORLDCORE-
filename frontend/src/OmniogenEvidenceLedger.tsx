import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

type Receipt = {
  sequence: number; receipt_id: string; occurred_at: string; mission_id: string;
  event_type: string; actor_id: string; details: Record<string, unknown>;
  previous_hash: string; receipt_hash: string;
};

export default function OmniogenEvidenceLedger() {
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [verification, setVerification] = useState<{ valid: boolean; checked: number; head_hash?: string; broken_at?: number; reason?: string | null } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const result = await api.executionEvidence();
      setReceipts(result.receipts);
      setVerification(result.verification);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Evidence ledger is unavailable.");
    } finally { setBusy(false); }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  return <section className="omni-detail" aria-label="OMNIOGEN execution evidence ledger">
    <div className="omni-tag">09 / PROOF-CARRYING EXECUTION</div>
    <h3>Execution Evidence Ledger</h3>
    <p>Každé vytvoření kontraktu, povolení, zamítnutí a odvolání vytváří navázaný záznam. Řetězec lze ověřit lokálně bez externí služby.</p>
    <div className="omni-row"><span>Integrita řetězce</span><strong>{verification ? (verification.valid ? "VALID" : "INTEGRITY ERROR") : "CHECKING"}</strong></div>
    <div className="omni-row"><span>Ověřené záznamy</span><strong>{verification?.checked ?? "—"}</strong></div>
    {verification?.head_hash && <div className="omni-row"><span>Aktuální hash</span><strong>{verification.head_hash.slice(0, 20)}…</strong></div>}
    {verification && !verification.valid && <div className="omni-alert">Narušení řetězce u záznamu {verification.broken_at ?? "?"}: {verification.reason}</div>}
    {error && <div className="omni-alert" role="alert">{error}</div>}
    <button className="omni-action" type="button" disabled={busy} onClick={() => void refresh()}>{busy ? "Ověřuji…" : "Obnovit a ověřit řetězec"}</button>
    <div className="omni-contract">
      {receipts.length === 0 && <p>Zatím nejsou zaznamenány žádné události.</p>}
      {receipts.map((item) => <div className="omni-row" key={item.receipt_id}>
        <span>#{item.sequence} · {item.event_type}<br />{new Date(item.occurred_at).toLocaleString()}</span>
        <strong title={item.receipt_hash}>{item.receipt_hash.slice(0, 14)}…</strong>
      </div>)}
    </div>
    <p className="omni-note">SHA-256 hash chain detekuje změny v řetězci; sám o sobě nezaručuje odolnost proti útočníkovi s možností přepsat celou databázi. Digitální podpisy, externí kotvení a tenant izolace jsou další kroky.</p>
  </section>;
}
