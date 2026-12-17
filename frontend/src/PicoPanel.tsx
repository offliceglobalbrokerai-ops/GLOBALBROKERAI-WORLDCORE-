import { useCallback, useEffect, useState } from "react";
import { api, type PicoMetric, type PicoObservation, type PicoSummary } from "./api";
import { formatMetricValue, sparklinePoints } from "./pico";

export default function PicoPanel() {
  const [metrics, setMetrics] = useState<PicoMetric[]>([]);
  const [selected, setSelected] = useState("");
  const [history, setHistory] = useState<PicoObservation[]>([]);
  const [summary, setSummary] = useState<PicoSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await api.picoMetrics();
      setMetrics(result.metrics);
      const next = result.metrics.some((item) => item.metric_id === selected)
        ? selected : result.metrics[0]?.metric_id ?? "";
      setSelected(next);
      if (!next) { setHistory([]); setSummary(null); }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "PICO request failed");
    } finally { setLoading(false); }
  }, [selected]);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    Promise.all([api.picoHistory(selected), api.picoSummary(selected)])
      .then(([historyResult, summaryResult]) => {
        if (active) { setHistory(historyResult.observations); setSummary(summaryResult); }
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Metric history failed");
      });
    return () => { active = false; };
  }, [selected, metrics]);

  async function removeSelected() {
    if (!selected) return;
    setBusy(true); setError("");
    try {
      await api.deletePicoMetric(selected);
      setSelected("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Metric deletion failed");
    } finally { setBusy(false); }
  }

  return <section className="panel pico-panel">
    <div className="panel-heading">
      <div><p className="eyebrow">PICO INTELLIGENCE</p><h2>Metric explorer</h2></div>
      <button className="secondary" onClick={() => void refresh()} disabled={loading || busy}>Refresh metrics</button>
    </div>
    {error && <p className="pico-error" role="alert">{error}</p>}
    {loading ? <p className="muted">Loading metric catalogue...</p> : metrics.length === 0 ?
      <p className="empty">No stored metrics yet. Submit observations to POST /pico/analyze.</p> :
      <div className="pico-layout">
        <aside className="pico-list" aria-label="Stored metrics">
          {metrics.map((metric) => <button key={metric.metric_id} className={selected === metric.metric_id ? "pico-choice active" : "pico-choice"} onClick={() => setSelected(metric.metric_id)}>
            <strong>{metric.metric_id}</strong><span>{metric.observation_count} observations · {metric.source_count} sources</span>
          </button>)}
        </aside>
        <div className="pico-detail">
          <div className="pico-detail-head"><div><p className="eyebrow">SELECTED METRIC</p><h3>{selected}</h3></div><button className="text-button danger-text" onClick={() => void removeSelected()} disabled={busy}>Delete history</button></div>
          {summary && <>
            <div className="pico-stats">
              <div><span>Latest</span><strong>{formatMetricValue(summary.latest_value)}</strong></div>
              <div><span>Average</span><strong>{formatMetricValue(summary.mean)}</strong></div>
              <div><span>Minimum / maximum</span><strong>{formatMetricValue(summary.minimum)} / {formatMetricValue(summary.maximum)}</strong></div>
              <div><span>Change</span><strong>{formatMetricValue(summary.percent_change)}{summary.percent_change === null ? "" : "%"}</strong></div>
            </div>
            <div className="pico-chart" role="img" aria-label={`History chart for ${selected}`}>
              <svg viewBox="0 0 640 120" preserveAspectRatio="none"><polyline points={sparklinePoints(history)} fill="none" stroke="currentColor" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" /></svg>
              <div><span>{history.length} displayed observations</span><span>{summary.direction}</span></div>
            </div>
            <p className="muted pico-explanation">{summary.explanation}</p>
          </>}
        </div>
      </div>}
  </section>;
}
