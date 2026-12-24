import { useCallback, useEffect, useState } from "react";
import {
  api,
  type KernelAuditEntry,
  type KernelDoctorReport,
  type KernelEventEntry,
  type KernelHealthReport,
  type KernelStatus,
} from "./api";

type RuntimeData = {
  status: KernelStatus;
  health: KernelHealthReport;
  doctor: KernelDoctorReport;
  auditIntegrity: Record<string, unknown>;
  audit: KernelAuditEntry[];
  events: KernelEventEntry[];
  grants: Record<string, string[]>;
  modules: Array<{ module_id: string; version: string; state: string; dependencies?: string[] }>;
};

function readable(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Ano" : "Ne";
  if (typeof value === "string" || typeof value === "number") return String(value);
  return JSON.stringify(value);
}

function RuntimeRow({ label, value }: { label: string; value: unknown }) {
  return <div className="status-row"><span>{label}</span><strong>{readable(value)}</strong></div>;
}

export default function KernelRuntimePanel({ onClose }: { onClose: () => void }) {
  const [data, setData] = useState<RuntimeData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [status, health, doctor, auditIntegrity, audit, events, capabilities, modules] = await Promise.all([
        api.kernelStatus(),
        api.kernelHealth(),
        api.kernelSelfDoctor(),
        api.kernelAuditIntegrity(),
        api.kernelAudit(),
        api.kernelEvents(),
        api.kernelCapabilities(),
        api.modules(),
      ]);
      setData({
        status, health, doctor, auditIntegrity,
        audit: audit.entries, events: events.events,
        grants: capabilities.grants, modules: modules.modules,
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Kernel Runtime data is unavailable");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  return (
    <section className="panel" aria-label="Kernel Runtime control center" style={{ marginBottom: 24 }}>
      <div className="panel-heading">
        <div><p className="eyebrow">KERNEL / RUNTIME CONTROL CENTER</p><h2>Kernel Runtime X</h2><p className="muted">Ovládací centrum skutečně dostupných funkcí jádra.</p></div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="secondary" onClick={() => void refresh()} disabled={loading}>Obnovit stav</button>
          <button className="secondary" onClick={onClose}>Zavřít detail</button>
        </div>
      </div>

      {error && <div className="alert" role="alert">{error}</div>}
      {loading && !data && <p className="muted">Načítám skutečný stav Kernel Runtime…</p>}

      {data && <>
        <div className="metrics" style={{ marginBottom: 20 }}>
          <article className="metric"><span>Runtime</span><strong>{data.status.status}</strong></article>
          <article className="metric"><span>Moduly</span><strong>{data.status.modules_total}</strong></article>
          <article className="metric"><span>Aktivní moduly</span><strong>{data.status.modules_enabled}</strong></article>
          <article className="metric"><span>Oprávnění</span><strong>{data.status.capability_grants}</strong></article>
        </div>

        <div className="lower-grid">
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">01 / RUNTIME CORE</p><h3>Provozní jádro</h3></div><span className={data.health.ok ? "status-good" : "status-bad"}>{data.health.status.toUpperCase()}</span></div>
            <RuntimeRow label="Datové úložiště" value={data.status.persistence} />
            <RuntimeRow label="Spouštění pluginů" value={data.status.execution} />
            <RuntimeRow label="Obnova přerušených úloh" value={data.status.execution_recovery_enabled} />
            <RuntimeRow label="Event subscribers" value={data.status.event_subscribers} />
            <RuntimeRow label="Worker pool" value={data.status.worker_pool} />
          </div>

          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">02 / SELF-DOCTOR</p><h3>Diagnostika jádra</h3></div><span className={data.doctor.ok ? "status-good" : "status-bad"}>{data.doctor.status.toUpperCase()}</span></div>
            <RuntimeRow label="Kontroly" value={data.doctor.summary.checks} />
            <RuntimeRow label="Nálezy" value={data.doctor.summary.findings} />
            <RuntimeRow label="Kritické" value={data.doctor.summary.critical} />
            <RuntimeRow label="Vysoká priorita" value={data.doctor.summary.high} />
            <RuntimeRow label="Režim" value={data.doctor.read_only ? "Pouze diagnostika – bez automatických oprav" : "Neznámý"} />
          </div>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">03 / HEALTH MONITOR</p><h3>Kontroly komponent</h3></div><span className="tag">{Object.keys(data.health.checks).length} KONTROL</span></div>
          <div className="status-list">
            {Object.entries(data.health.checks).map(([name, check]) => (
              <div className="status-row" key={name}>
                <span>{name.replaceAll("_", " ")}</span>
                <strong className={check.ok === true ? "status-good" : "status-bad"}>{check.ok === true ? "OK" : "Prověřit"} · {readable(check.mode ?? check.reason ?? check.integrity ?? "")}</strong>
              </div>
            ))}
          </div>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">04 / DIAGNOSTIC FINDINGS</p><h3>Nálezy a doporučení</h3></div></div>
          {data.doctor.findings.length === 0 ? <p className="muted">Self-Doctor nyní nehlásí žádné nálezy.</p> : data.doctor.findings.map((finding, index) => (
            <div className="list-row" key={finding.check + index} style={{ display: "block" }}>
              <strong>{finding.severity.toUpperCase()} · {finding.title}</strong>
              <p>{finding.recommendation}</p>
              <small>{finding.check} · automatická oprava: {finding.automatic_repair ? "povolena" : "zakázána"}</small>
            </div>
          ))}
        </div>

        <div className="lower-grid" style={{ marginTop: 16 }}>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">05 / AUDIT CENTER</p><h3>Integrita auditu</h3></div><span className={(data.auditIntegrity.ok === true) ? "status-good" : "status-bad"}>{data.auditIntegrity.ok === true ? "OVĚŘENO" : "STAV KONTROLY"}</span></div>
            {Object.entries(data.auditIntegrity).map(([key, value]) => <RuntimeRow key={key} label={key} value={value} />)}
            <div className="subheading">Poslední auditní záznamy</div>
            {data.audit.slice(0, 8).map((entry, index) => <div className="list-row" key={String(entry.event_id ?? entry.entry_id ?? index)}><strong>{readable(entry.event_name ?? entry.action ?? entry.name ?? "Audit entry")}</strong><span>{readable(entry.occurred_at ?? entry.created_at ?? entry.timestamp)}</span></div>)}
            {data.audit.length === 0 && <p className="muted">Auditní záznamy nejsou k dispozici.</p>}
          </div>

          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">06 / EVENT JOURNAL</p><h3>Události Runtime</h3></div><span className="tag">{data.events.length} ZÁZNAMŮ</span></div>
            {data.events.slice(0, 10).map((event, index) => <div className="list-row" key={String(event.event_id ?? index)}><strong>{readable(event.name ?? event.event_name ?? "Kernel event")}</strong><span>{readable(event.occurred_at ?? event.timestamp)}</span></div>)}
            {data.events.length === 0 && <p className="muted">Zatím žádné události.</p>}
          </div>
        </div>

        <div className="lower-grid" style={{ marginTop: 16 }}>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">07 / MODULE REGISTRY</p><h3>Registr modulů</h3></div><span className="tag">{data.modules.length} MODULŮ</span></div>
            {data.modules.map((module) => <div className="list-row" key={module.module_id}><strong>{module.module_id}</strong><span>{module.version} · {module.state}{module.dependencies?.length ? " · závislosti: " + module.dependencies.join(", ") : ""}</span></div>)}
            {data.modules.length === 0 && <p className="muted">Nejsou registrovány žádné externí moduly.</p>}
          </div>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">08 / CAPABILITY GOVERNANCE</p><h3>Oprávnění modulů</h3></div></div>
            {Object.entries(data.grants).map(([moduleId, grants]) => <div className="list-row" key={moduleId}><strong>{moduleId}</strong><span>{grants.join(", ") || "Bez oprávnění"}</span></div>)}
            {Object.keys(data.grants).length === 0 && <p className="muted">Nejsou udělena žádná oprávnění.</p>}
          </div>
        </div>
        <p className="hint">Tento panel zobrazuje stavové snímky z dostupných API. Průběžné CPU/RAM telemetrie, automatické opravy a prediktivní model zde nejsou vydávány za hotové funkce.</p>
      </>}
    </section>
  );
}
