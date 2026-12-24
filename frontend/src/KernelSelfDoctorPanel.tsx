import { useCallback, useEffect, useState } from "react";
import { api, type KernelDoctorReport, type KernelRepairOperation } from "./api";

function severityLabel(value: string) {
  return ({ critical: "KRITICKÁ", high: "VYSOKÁ", medium: "STŘEDNÍ", low: "NÍZKÁ", info: "INFORMACE" } as Record<string, string>)[value] ?? value.toUpperCase();
}

export default function KernelSelfDoctorPanel() {
  const [report, setReport] = useState<KernelDoctorReport | null>(null);
  const [operations, setOperations] = useState<KernelRepairOperation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [diagnosis, catalogue] = await Promise.all([
        api.kernelSelfDoctor(),
        api.kernelRepairOperations()
      ]);
      setReport(diagnosis);
      setOperations(catalogue.operations);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Diagnostika Kernelu se nezdařila.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <section className="panel kernel-doctor-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">KERNEL RUNTIME / SELF-DOCTOR</p><h2>Diagnostika a opravy</h2></div>
        <span className={report?.healthy ? "status-good" : "status-bad"}>
          {loading ? "KONTROLA…" : report?.healthy ? "JÁDRO V POŘÁDKU" : "VYŽADUJE POZORNOST"}
        </span>
      </div>
      <p className="muted">Kontrola je pouze čtecí. Zjištění seřazuje podle závažnosti a uvádí doporučený bezpečný další krok.</p>
      {error && <div className="alert" role="alert">{error}</div>}
      <div className="kernel-doctor-toolbar">
        <div className="kernel-doctor-count"><strong>{report?.finding_count ?? "—"}</strong><span>zjištěných problémů</span></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading}>Spustit diagnostiku</button>
      </div>
      {!loading && report && report.findings.length === 0 && (
        <div className="kernel-doctor-empty"><strong>Žádné závady v kontrolovaných oblastech.</strong><span>To není certifikace bezpečnosti sandboxu ani náhrada integračních testů.</span></div>
      )}
      <div className="kernel-doctor-findings">
        {report?.findings.map((finding) => (
          <article className="kernel-doctor-finding" key={finding.finding_id}>
            <div className="kernel-doctor-finding-top">
              <strong>{finding.title}</strong>
              <span className={`kernel-severity severity-${finding.severity}`}>{severityLabel(finding.severity)}</span>
            </div>
            <div className="kernel-doctor-component">{finding.component} · ID {finding.finding_id}</div>
            <p>{finding.detail}</p>
            <div className="kernel-doctor-recommendation"><b>Doporučený postup:</b> {finding.recommended_action}</div>
            <details className="kernel-doctor-evidence">
              <summary>Technický důkaz</summary>
              <pre>{JSON.stringify(finding.evidence, null, 2)}</pre>
            </details>
          </article>
        ))}
      </div>
      <div className="kernel-doctor-repairs">
        <div className="subheading">POVOLENÉ OPRAVNÉ OPERACE</div>
        {operations.length === 0
          ? <p className="muted">Zatím nejsou registrovány žádné automatické opravy. Jádro proto samo nespouští změny ani příkazy. Nová operace musí mít výslovně definované riziko, ověření výsledku a rollback, pokud je vratná.</p>
          : operations.map((operation) => (
            <div className="list-row" key={operation.name}>
              <strong>{operation.name}</strong>
              <span>{operation.risk.toUpperCase()} · {operation.reversible ? "VRATNÁ" : "NEVRATNÁ"} · {operation.has_rollback ? "ROLLBACK" : "BEZ ROLLBACKU"}</span>
            </div>
          ))}
      </div>
      <div className="kernel-doctor-safety">Schválení operátorem je povinné. Selhání ověření spouští rollback pouze u výslovně vratných operací. Nevratné zásahy se nikdy nevydávají za vrácené.</div>
    </section>
  );
}
