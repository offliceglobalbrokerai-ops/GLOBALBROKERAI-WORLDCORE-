import { useCallback, useEffect, useState } from "react";
import { api, type OmegaWorldTestXReport, type OmegaWorldTestXStatus } from "./api";

export default function OmegaWorldTestXPanel() {
  const [status, setStatus] = useState<OmegaWorldTestXStatus | null>(null);
  const [report, setReport] = useState<OmegaWorldTestXReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedProfile, setSelectedProfile] = useState("functional");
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

  async function runProfile(profileId: string) {
    setBusy(true);
    setError("");
    setMessage("Vybraná testovací sada běží lokálně. Může to trvat několik minut.");
    try {
      const result = await api.omegaWorldTestXRunProfile(profileId);
      setReport(result.report);
      setMessage(result.report.status === "passed"
        ? "Testovací sada byla dokončena úspěšně."
        : "Testovací sada skončila s chybami. Prohlédněte si výsledky.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Spuštění testů selhalo");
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
      <p className="muted">Lokální testovací centrum. Každá sekce spouští pouze předem povolené testovací soubory projektu.</p>
      <div className="omega-profile-grid">
        {(status?.profiles ?? []).map((profile) => (
          <button
            className={selectedProfile === profile.profile_id ? "omega-profile-card active" : "omega-profile-card"}
            key={profile.profile_id}
            type="button"
            disabled={!profile.ready || busy}
            onClick={() => setSelectedProfile(profile.profile_id)}
          >
            <strong>{profile.title}</strong>
            <small>{profile.description}</small>
            <span>{profile.ready ? `${profile.available_suite_count} sad připraveno` : profile.implemented ? `Chybí ${profile.missing_suites.length} sad` : "Zatím není implementováno"}</span>
          </button>
        ))}
      </div>
      <div className="omega-test-status-grid">
        <div><strong>{status?.declared_test_count ?? "—"}</strong><small>deklarované testy</small></div>
        <div><strong>{status?.suite_available ? "ANO" : "NE"}</strong><small>akceptační sada</small></div>
        <div><strong>{status?.runner_available ? "ANO" : "NE"}</strong><small>pytest dostupný</small></div>
        <div><strong>{report ? report.status.toUpperCase() : "—"}</strong><small>poslední výsledek</small></div>
      </div>
      <div className="omega-test-actions">
        <button className="primary" type="button" onClick={() => void runProfile(selectedProfile)} disabled={busy || !status?.profiles.find((item) => item.profile_id === selectedProfile)?.ready}>
          {busy ? "Probíhá testování…" : "Spustit vybranou sadu"}
        </button>
        <button className="secondary" type="button" onClick={() => void refresh()} disabled={busy}>Obnovit stav</button>
      </div>
      {busy && <div className="omega-test-running" role="status"><span className="omega-test-pulse" />{message}</div>}
      {!busy && message && <p className="muted" role="status">{message}</p>}
      {error && <p className="alert" role="alert">{error}</p>}
      {report && <>
        <div className="omega-test-result-heading">
          <div><p className="eyebrow">POSLEDNÍ VÝSLEDEK · {report.profile_title ?? report.profile ?? "TEST"}</p><h3 className={report.status === "passed" ? "status-good" : "status-bad"}>{report.status.toUpperCase()}</h3></div>
          <span className="tag">{report.duration_seconds.toFixed(2)} s</span>
        </div>
        <div className="omega-test-counts">
          {["passed", "failed", "skipped", "xfailed", "xpassed"].map((key) => (
            <div key={key}><strong>{counts[key] ?? 0}</strong><small>{key}</small></div>
          ))}
        </div>
        {report.performance_metrics && (
          <div className="omega-test-performance">
            <strong>Naměřený výkon – lokální registr OMEGA</strong>
            <div className="omega-test-performance-grid">
              <div><small>Souběžní pracovníci</small><b>{report.performance_metrics.workers_observed ?? "—"}</b></div>
              <div><small>Počet dotazů</small><b>{report.performance_metrics.iterations ?? "—"}</b></div>
              <div><small>Propustnost / s</small><b>{report.performance_metrics.throughput_per_second ?? "—"}</b></div>
              <div><small>Latence p50</small><b>{report.performance_metrics.latency_p50_ms ?? "—"} ms</b></div>
              <div><small>Latence p95</small><b>{report.performance_metrics.latency_p95_ms ?? "—"} ms</b></div>
              <div><small>Maximum paměti</small><b>{report.performance_metrics.peak_traced_memory_bytes ?? "—"} B</b></div>
            </div>
            <small>{report.performance_metrics.tracemalloc_preexisting ? "Trasování paměti bylo aktivní už před testem; údaj je procesní maximum." : "Trasování paměti spustil testovací běh."}</small>
            <small>Měření se týká pouze souběžného čtení registru; nevyjadřuje kapacitu celé platformy.</small>
          </div>
        )}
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
      <p className="omega-test-footnote">Testy běží v lokálním backendu. Výsledek se vztahuje pouze na vybranou sadu; nejde o bezpečnostní audit ani certifikaci.</p>
    </section>
  );
}
