import { useCallback, useEffect, useState } from "react";
import { api, type OmegaWorldTestXReport, type OmegaWorldTestXStatus } from "./api";

export default function OmegaWorldTestXPanel() {
  const [status, setStatus] = useState<OmegaWorldTestXStatus | null>(null);
  const [report, setReport] = useState<OmegaWorldTestXReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const payload = await api.omegaWorldTestXStatus();
      setStatus(payload);
      if (!report && payload.latest_report_available) {
        const latestPayload = await api.omegaWorldTestXLatest();
        setReport(latestPayload.report);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Test runner connection failed");
    }
  }, [report]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function runAcceptance() {
    setBusy(true);
    setError("");
    setMessage("Acceptance suite is running locally. This may take several minutes.");
    try {
      const result = await api.omegaWorldTestXRun();
      setReport(result.report);
      setMessage(result.report.status === "passed"
        ? "Acceptance suite completed successfully."
        : "Acceptance suite completed with failures. Review the evidence below.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Acceptance run failed");
      setMessage("");
    } finally {
      setBusy(false);
    }
  }

  const counts = report?.counts ?? {};
  return (
    <section className="panel omega-world-test-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">TESTING & EVIDENCE</p><h2>OMEGA WORLD TEST X</h2></div>
        <span className={status?.ready ? "status-good" : "status-bad"}>{status?.ready ? "RUNNER READY" : "NOT READY"}</span>
      </div>
      <p className="muted">Samostatné lokální testovací centrum. Spouští pevně určenou OMEGA acceptance suite, ne libovolný kód.</p>
      <div className="omega-test-status-grid">
        <div><strong>{status?.declared_test_count ?? "—"}</strong><small>deklarované testy</small></div>
        <div><strong>{status?.suite_available ? "ANO" : "NE"}</strong><small>akceptační sada</small></div>
        <div><strong>{status?.runner_available ? "ANO" : "NE"}</strong><small>pytest dostupný</small></div>
        <div><strong>{report ? report.status.toUpperCase() : "—"}</strong><small>poslední výsledek</small></div>
      </div>
      <div className="omega-test-actions">
        <button className="primary" type="button" onClick={() => void runAcceptance()} disabled={busy || !status?.ready}>
          {busy ? "Probíhá testování…" : "Spustit akceptační test"}
        </button>
        <button className="secondary" type="button" onClick={() => void refresh()} disabled={busy}>Obnovit stav</button>
      </div>
      {busy && <div className="omega-test-running" role="status"><span className="omega-test-pulse" />{message}</div>}
      {!busy && message && <p className="muted" role="status">{message}</p>}
      {error && <p className="alert" role="alert">{error}</p>}
      {report && <>
        <div className="omega-test-result-heading">
          <div><p className="eyebrow">LATEST ACCEPTANCE REPORT</p><h3 className={report.status === "passed" ? "status-good" : "status-bad"}>{report.status.toUpperCase()}</h3></div>
          <span className="tag">{report.duration_seconds.toFixed(2)} s</span>
        </div>
        <div className="omega-test-counts">
          {["passed", "failed", "skipped", "xfailed", "xpassed"].map((key) => (
            <div key={key}><strong>{counts[key] ?? 0}</strong><small>{key}</small></div>
          ))}
        </div>
        <div className="omega-test-results">
          {report.tests.map((test, index) => (
            <details className="omega-test-row" key={test.nodeid + test.phase + index}>
              <summary><span className={test.outcome === "passed" ? "status-good" : test.outcome === "failed" ? "status-bad" : "muted"}>{test.outcome.toUpperCase()}</span><strong>{test.nodeid}</strong><small>{test.duration_seconds.toFixed(3)} s</small></summary>
              {test.message && <pre>{test.message}</pre>}
            </details>
          ))}
        </div>
        <div className="omega-test-limitations"><strong>Rozsah výsledku</strong><ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul></div>
      </>}
      <p className="omega-test-footnote">Testy běží v lokálním backendu. Výsledek platí pouze pro uvedenou acceptance suite; nejde o bezpečnostní audit ani certifikaci.</p>
    </section>
  );
}
