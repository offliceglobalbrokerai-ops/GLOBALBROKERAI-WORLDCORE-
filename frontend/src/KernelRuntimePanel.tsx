import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  api,
  type KernelAuditEntry,
  type KernelDoctorReport,
  type KernelEventEntry,
  type KernelHealthReport,
  type KernelRepairPlan,
  type KernelRecoveryAssessment,
  type KernelStatus,
  type KernelLicenseStatus,
} from "./api";

type KernelModule = {
  module_id: string;
  version: string;
  state: string;
  dependencies?: string[];
  dependency_constraints?: Record<string, string>;
};
type KernelSetting = { key: string; value: unknown; updated_at?: string };
type RuntimeData = {
  status: KernelStatus;
  license: KernelLicenseStatus;
  health: KernelHealthReport;
  doctor: KernelDoctorReport;
  recovery: KernelRecoveryAssessment;
  auditIntegrity: Record<string, unknown>;
  audit: KernelAuditEntry[];
  events: KernelEventEntry[];
  grants: Record<string, string[]>;
  modules: KernelModule[];
  settings: KernelSetting[];
};

function readable(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Ano" : "Ne";
  if (typeof value === "string" || typeof value === "number") return String(value);
  try { return JSON.stringify(value); } catch { return String(value); }
}

function RuntimeRow({ label, value }: { label: string; value: unknown }) {
  return <div className="status-row"><span>{label}</span><strong>{readable(value)}</strong></div>;
}

export default function KernelRuntimePanel({ onClose }: { onClose: () => void }) {
  const [data, setData] = useState<RuntimeData | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [moduleId, setModuleId] = useState("");
  const [moduleVersion, setModuleVersion] = useState("1.0.0");
  const [dependencies, setDependencies] = useState("");
  const [capabilityDrafts, setCapabilityDrafts] = useState<Record<string, string>>({});
  const [configKey, setConfigKey] = useState("");
  const [configValue, setConfigValue] = useState("{}");
  const [repairPlan, setRepairPlan] = useState<KernelRepairPlan | null>(null);
  const [licenseJson, setLicenseJson] = useState("");
  const [licenseTenant, setLicenseTenant] = useState("");
  const [revocationJson, setRevocationJson] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [status, license, health, doctor, recovery, auditIntegrity, audit, events, capabilities, modules, config] = await Promise.all([
        api.kernelStatus(),
        api.kernelLicenseStatus(),
        api.kernelHealth(),
        api.kernelSelfDoctor(),
        api.kernelRecoveryAssessment(),
        api.kernelAuditIntegrity(),
        api.kernelAudit(),
        api.kernelEvents(),
        api.kernelCapabilities(),
        api.modules(),
        api.kernelConfig(),
      ]);
      setData({
        status, license, health, doctor, recovery, auditIntegrity,
        audit: audit.entries, events: events.events,
        grants: capabilities.grants, modules: modules.modules,
        settings: config.settings,
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Kernel Runtime data is unavailable");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function perform(action: () => Promise<unknown>, successMessage: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(successMessage);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Operaci Kernel Runtime se nepodařilo provést.");
    } finally {
      setBusy(false);
    }
  }

  async function registerModule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = moduleId.trim();
    const version = moduleVersion.trim();
    if (!id || !version) return;
    await perform(
      () => api.kernelRegisterModule({
        module_id: id,
        version,
        dependencies: dependencies.split(",").map((item) => item.trim()).filter(Boolean),
      }),
      `Modul ${id} byl zaregistrován.`,
    );
    setModuleId("");
    setDependencies("");
  }

  async function saveConfig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!configKey.trim()) return;
    let value: unknown;
    try { value = JSON.parse(configValue); }
    catch { setError("Hodnota konfigurace musí být platný JSON."); return; }
    await perform(() => api.kernelSetConfig(configKey.trim(), value), "Konfigurace byla uložena.");
  }

  async function changeModule(module: KernelModule, action: "enable" | "disable" | "unregister") {
    if (action === "unregister" && !window.confirm(
      `Opravdu odstranit modul ${module.module_id}? Operace odstraní jeho registraci a oprávnění.`
    )) return;
    const run = action === "enable"
      ? () => api.kernelEnableModule(module.module_id)
      : action === "disable"
        ? () => api.kernelDisableModule(module.module_id)
        : () => api.kernelUnregisterModule(module.module_id);
    await perform(run, action === "enable" ? "Modul byl aktivován." : action === "disable" ? "Modul byl deaktivován." : "Modul byl odregistrován.");
  }

  async function changeCapability(moduleIdValue: string, capability: string, action: "grant" | "revoke") {
    const normalized = capability.trim();
    if (!normalized) return;
    await perform(
      () => action === "grant"
        ? api.kernelGrantCapability(moduleIdValue, normalized)
        : api.kernelRevokeCapability(moduleIdValue, normalized),
      action === "grant" ? "Oprávnění bylo uděleno." : "Oprávnění bylo odebráno.",
    );
    if (action === "grant") {
      setCapabilityDrafts((current) => ({ ...current, [moduleIdValue]: "" }));
    }
  }


  async function installLicense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let document: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(licenseJson);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error();
      document = parsed as Record<string, unknown>;
    } catch { setError("Licence musí být platný JSON objekt podepsaného dokumentu."); return; }
    await perform(
      () => api.kernelInstallLicense(document, licenseTenant.trim() || null),
      "Podepsaná licence byla ověřena a nainstalována.",
    );
  }

  async function installRevocations(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let document: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(revocationJson);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error();
      document = parsed as Record<string, unknown>;
    } catch { setError("Revokační manifest musí být platný JSON objekt."); return; }
    if (!window.confirm("Nainstalovat podepsaný revokační snapshot? Odebraná licence zůstane zablokovaná.")) return;
    await perform(
      () => api.kernelInstallLicenseRevocations(document),
      "Podepsaný revokační snapshot byl ověřen a nainstalován.",
    );
  }
  async function createRepairPlan() {
    setBusy(true); setError(""); setNotice("");
    try {
      const plan = await api.kernelCreateRepairPlan();
      setRepairPlan(plan);
      setNotice("Repair Planner vytvořil návrh. Žádná oprava nebyla provedena.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Návrh opravy se nepodařilo vytvořit.");
    } finally { setBusy(false); }
  }

  async function approveRepairPlan() {
    if (!repairPlan || !window.confirm("Schválit přesně tento plán oprav? Schválení samo o sobě opravu nespustí.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      setRepairPlan(await api.kernelApproveRepairPlan(repairPlan.plan_id, repairPlan.plan_digest));
      setNotice("Plán byl schválen. Provedení vyžaduje samostatný krok.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Schválení plánu selhalo.");
    } finally { setBusy(false); }
  }

  async function executeRepairPlan() {
    if (!repairPlan || !window.confirm("Spustit schválenou opravu? Nejprve se vytvoří záloha a výsledek se ověří.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await api.kernelExecuteRepairPlan(repairPlan.plan_id);
      setRepairPlan(result);
      setNotice(result.status === "applied" ? "Oprava byla provedena a ověřena." : "Oprava nebyla úspěšně ověřena; zkontrolujte stav rollbacku.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Provedení opravy selhalo.");
    } finally { setBusy(false); }
  }

  async function rollbackRepairPlan() {
    if (!repairPlan || !window.confirm("Vrátit ověřenou opravu pomocí uloženého recovery snapshotu?")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await api.kernelRollbackRepairPlan(repairPlan.plan_id);
      setRepairPlan(result);
      setNotice(result.status === "rolled_back" ? "Rollback byl dokončen." : "Rollback nebyl úspěšný; vyžaduje ruční kontrolu.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Rollback selhal.");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel" aria-label="OMNIOGEN Runtime Control Center" style={{ marginBottom: 24 }}>
      <div className="panel-heading">
        <div><p className="eyebrow">OMNIOGEN / CORE CONTROL CENTER</p><h2>OMNIOGEN Runtime</h2><p className="muted">Ovládací centrum funkcí jádra. Změny se provádějí přes skutečné Kernel API.</p></div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="secondary" onClick={() => void refresh()} disabled={loading || busy}>Obnovit stav</button>
          <button className="secondary" onClick={onClose}>Zavřít detail</button>
        </div>
      </div>

      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <div className="hint" role="status" style={{ marginBottom: 14 }}>{notice}</div>}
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
            <button className="secondary" style={{ marginTop: 14 }} onClick={() => void perform(() => api.kernelSelfDoctor(), "Nová diagnostika byla načtena.")} disabled={busy}>Spustit diagnostiku znovu</button>
          </div>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">02A / LICENSE MANAGER</p><h3>OMNIOGEN licence</h3></div><span className={data.license.valid === true ? "status-good" : "status-bad"}>{data.license.installed ? (data.license.valid ? "PLATNÁ" : "NEPLATNÁ") : "BEZ LICENCE"}</span></div>
          <div className="status-list">
            <RuntimeRow label="Ověřovací klíč" value={data.license.configured ? "Nakonfigurován" : "Není nakonfigurován"} />
            <RuntimeRow label="Licence" value={data.license.installed ? data.license.license_id : "Nenainstalována"} />
            <RuntimeRow label="Edice" value={data.license.edition} />
            <RuntimeRow label="Platnost do" value={data.license.expires_at} />
            <RuntimeRow label="Revokační sekvence" value={data.license.revocation_sequence} />
            <RuntimeRow label="Odvolané licence v snapshotu" value={data.license.revoked_count ?? 0} />
          </div>
          {data.license.features?.map((item) => <div className="status-row" key={item.feature}><span>{item.feature}</span><strong className={item.allowed ? "status-good" : "status-bad"}>{item.allowed ? "POVOLENO" : item.reason}</strong></div>)}
          {!data.license.configured && <p className="hint">Nejdříve nastavte důvěryhodný veřejný Ed25519 klíč v proměnné WORLDCORE_LICENSE_PUBLIC_KEY_MANIFEST. Soukromý podpisový klíč nikdy nepatří do zákaznické instalace.</p>}
          <form className="source-tools" onSubmit={(event) => void installLicense(event)}>
            <h4>INSTALOVAT PODEPSANOU LICENCI</h4>
            <label htmlFor="omniogen-license-tenant">Tenant ID (pokud je licence tenantově vázaná)</label>
            <input id="omniogen-license-tenant" value={licenseTenant} onChange={(event) => setLicenseTenant(event.target.value)} maxLength={160} placeholder="tenant-..." />
            <label htmlFor="omniogen-license-json">Podepsaný licenční dokument JSON</label>
            <textarea id="omniogen-license-json" value={licenseJson} onChange={(event) => setLicenseJson(event.target.value)} rows={5} maxLength={1048576} placeholder="Vložte celý podepsaný licenční dokument..." required />
            <button className="secondary" type="submit" disabled={busy || !data.license.configured || !licenseJson.trim()}>Ověřit a nainstalovat licenci</button>
          </form>
          <form className="source-tools" onSubmit={(event) => void installRevocations(event)}>
            <h4>AKTUALIZOVAT REVOKAČNÍ SNAPSHOT</h4>
            <label htmlFor="omniogen-revocation-json">Podepsaný revokační dokument JSON</label>
            <textarea id="omniogen-revocation-json" value={revocationJson} onChange={(event) => setRevocationJson(event.target.value)} rows={5} maxLength={1048576} placeholder="Vložte podepsaný revokační snapshot..." required />
            <button className="secondary" type="submit" disabled={busy || !data.license.configured || !revocationJson.trim()}>Ověřit a nainstalovat revokace</button>
          </form>
          <p className="hint">Licence a revokace se ověřují lokálně podpisem Ed25519. Offline zařízení se o nové revokaci dozví až po doručení nového snapshotu. Změny vyžadují roli global_admin.</p>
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
          <p className="hint">Jde o diagnostický snímek při načtení, nikoli o nepřetržitý CPU/RAM monitor.</p>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">04 / DIAGNOSTIC FINDINGS</p><h3>Nálezy a doporučení</h3></div></div>
          {data.doctor.findings.length === 0 ? <p className="muted">Self-Doctor nyní nehlásí žádné nálezy.</p> : data.doctor.findings.map((finding, index) => (
            <div className="list-row" key={finding.check + index} style={{ display: "block" }}>
              <strong>{finding.priority ?? "P1"} · {finding.severity.toUpperCase()} · {finding.title}</strong>
              <p>{finding.recommendation}</p>
              <small>{finding.check} · pořadí: {finding.priority_rank ?? "—"} · {finding.priority_reason ?? "Priorita vychází ze závažnosti nálezu."} · automatická oprava: {finding.automatic_repair ? "povolena" : "zakázána"}</small>
            </div>
          ))}
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading">
            <div><p className="eyebrow">04A / REPAIR PLANNER</p><h3>Návrh a schvalování oprav</h3></div>
            <span className="tag">{repairPlan?.status ?? "BEZ PLÁNU"}</span>
          </div>
          <p className="hint">Planner nejprve připraví návrhy a rizika. Oprava vyžaduje výslovné schválení, důvěryhodný opravný adaptér, zálohu a následné ověření.</p>
          <button className="secondary" onClick={() => void createRepairPlan()} disabled={busy}>Vytvořit plán z aktuální diagnostiky</button>
          {repairPlan && <>
            <div className="status-row"><span>ID plánu</span><strong>{repairPlan.plan_id}</strong></div>
            <div className="status-row"><span>Otisk plánu</span><strong>{repairPlan.plan_digest.slice(0, 16)}…</strong></div>
            {repairPlan.proposals.map((proposal, index) => (
              <div className="list-row" key={proposal.operation + index} style={{ display: "block" }}>
                <strong>{proposal.priority} · pořadí {proposal.priority_rank} · {proposal.severity.toUpperCase()} · {proposal.finding}</strong>
                <p>{proposal.recommendation}</p>
                <small>{proposal.priority_reason}{proposal.priority_floor_applied ? ` Nahlášená závažnost: ${proposal.reported_severity}.` : ""} · operace: {proposal.operation} · provozní riziko: {proposal.risk} · vratná: {proposal.reversible ? "ano" : "ne"} · {proposal.execution_note}</small>
              </div>
            ))}
            {repairPlan.proposals.length === 0 && <p className="muted">Diagnostika nenavrhla žádnou podporovanou opravu.</p>}
            {repairPlan.status === "pending_approval" && <button className="secondary" onClick={() => void approveRepairPlan()} disabled={busy}>Schválit plán</button>}
            {repairPlan.status === "approved" && <button className="secondary" onClick={() => void executeRepairPlan()} disabled={busy || repairPlan.proposals.length !== 1 || !repairPlan.proposals.every((item) => item.executable)}>Provést schválenou opravu</button>}
            {repairPlan.status === "applied" && <button className="secondary" onClick={() => void rollbackRepairPlan()} disabled={busy}>Vrátit opravu (rollback)</button>}
            {repairPlan.execution && <RuntimeRow label="Výsledek / rollback" value={repairPlan.execution} />}
          </>}
          <p className="hint">Pro diagnostické nálezy zatím nejsou registrované produkční opravné adaptéry. Plány a schválení se ukládají do SQLite; po restartu se dostupnost adaptérů z bezpečnostních důvodů resetuje a vyžaduje nové posouzení.</p>
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading">
            <div><p className="eyebrow">04B / RECOVERY MANAGER</p><h3>Vyhodnocení obnovy systému</h3></div>
            <span className={data.recovery.status === "clear" ? "status-good" : "status-bad"}>{data.recovery.status === "clear" ? "BEZ NÁLEZŮ" : "VYŽADUJE KONTROLU"}</span>
          </div>
          <div className="metrics" style={{ marginBottom: 14 }}>
            <article className="metric"><span>Zastaralá spuštění</span><strong>{data.recovery.stale_execution_count}</strong></article>
            <article className="metric"><span>Ve frontě</span><strong>{data.recovery.execution_status_counts.queued ?? 0}</strong></article>
            <article className="metric"><span>Běžící</span><strong>{data.recovery.execution_status_counts.running ?? 0}</strong></article>
            <article className="metric"><span>Plány vyžadující obnovu</span><strong>{(data.recovery.repair_plan_status_counts.recovery_required ?? 0) + (data.recovery.repair_plan_status_counts.integrity_error ?? 0)}</strong></article>
            <article className="metric"><span>Zálohy k úklidu</span><strong>{data.recovery.pending_snapshot_cleanup_count}</strong></article>
          </div>
          <div className="status-row"><span>Automatická obnova</span><strong className="status-good">Vypnuta – pouze návrhy</strong></div>
          <div className="status-row"><span>Poslední vyhodnocení</span><strong>{new Date(data.recovery.as_of).toLocaleString()}</strong></div>
          {data.recovery.findings.length === 0
            ? <p className="muted">Recovery Manager nezjistil žádný stav vyžadující zásah.</p>
            : data.recovery.findings.map((finding) => (
              <div className="list-row" key={finding.check + finding.priority_rank} style={{ display: "block" }}>
                <strong>{finding.priority} · {finding.severity.toUpperCase()} · {finding.title}</strong>
                <p>{finding.recommendation}</p>
                <small>{finding.check} · navržený postup: {finding.proposed_operation} · vyžaduje schválení: ano · automaticky spustitelné: ne</small>
              </div>
            ))}
          <p className="hint">{data.recovery.operator_notice}</p>
          <button className="secondary" onClick={() => void refresh()} disabled={loading || busy}>Znovu vyhodnotit obnovu</button>
        </div>

        <div className="lower-grid" style={{ marginTop: 16 }}>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">05 / AUDIT CENTER</p><h3>Integrita auditu</h3></div><span className={data.auditIntegrity.ok === true ? "status-good" : "status-bad"}>{data.auditIntegrity.ok === true ? "OVĚŘENO" : "STAV KONTROLY"}</span></div>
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

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">07 / MODULE REGISTRY</p><h3>Registrace a řízení modulů</h3></div><span className="tag">{data.modules.length} MODULŮ</span></div>
          <form className="source-tools" onSubmit={(event) => void registerModule(event)}>
            <h4>REGISTROVAT NOVÝ MODUL</h4>
            <label htmlFor="kernel-module-id">Identifikátor modulu</label>
            <input id="kernel-module-id" value={moduleId} onChange={(event) => setModuleId(event.target.value)} placeholder="např. analytics.engine" required maxLength={128} />
            <div className="field-row">
              <div><label htmlFor="kernel-module-version">Verze</label><input id="kernel-module-version" value={moduleVersion} onChange={(event) => setModuleVersion(event.target.value)} required maxLength={100} /></div>
              <div><label htmlFor="kernel-module-deps">Závislosti (oddělené čárkou)</label><input id="kernel-module-deps" value={dependencies} onChange={(event) => setDependencies(event.target.value)} placeholder="base.module, storage.core" /></div>
            </div>
            <button className="secondary" type="submit" disabled={busy || !moduleId.trim()}>Zaregistrovat modul</button>
            <p className="hint">Registrace ukládá metadata. Nespouští ani neinstaluje cizí kód.</p>
          </form>
          {data.modules.map((module) => (
            <div className="source-tools" key={module.module_id}>
              <div className="list-row"><strong>{module.module_id}</strong><span>{module.version} · {module.state}</span></div>
              <RuntimeRow label="Závislosti" value={module.dependencies?.join(", ") || "Žádné"} />
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 12 }}>
                {module.state === "enabled"
                  ? <button className="secondary" onClick={() => void changeModule(module, "disable")} disabled={busy}>Deaktivovat</button>
                  : <button className="secondary" onClick={() => void changeModule(module, "enable")} disabled={busy}>Aktivovat</button>}
                <button className="secondary" onClick={() => void changeModule(module, "unregister")} disabled={busy || module.state === "enabled"}>Odregistrovat</button>
              </div>
              <div className="subheading">Oprávnění modulu</div>
              {(data.grants[module.module_id] ?? []).map((capability) => (
                <div className="list-row" key={capability}>
                  <strong>{capability}</strong>
                  <button className="text-button" onClick={() => void changeCapability(module.module_id, capability, "revoke")} disabled={busy}>Odebrat</button>
                </div>
              ))}
              <div className="field-row">
                <div><label htmlFor={`cap-${module.module_id}`}>Nové oprávnění</label><input id={`cap-${module.module_id}`} value={capabilityDrafts[module.module_id] ?? ""} onChange={(event) => setCapabilityDrafts((current) => ({ ...current, [module.module_id]: event.target.value }))} placeholder="např. storage.read" maxLength={128} /></div>
                <div style={{ display: "flex", alignItems: "end" }}><button className="secondary" onClick={() => void changeCapability(module.module_id, capabilityDrafts[module.module_id] ?? "", "grant")} disabled={busy || !(capabilityDrafts[module.module_id] ?? "").trim()}>Udělit oprávnění</button></div>
              </div>
            </div>
          ))}
          {data.modules.length === 0 && <p className="muted">Nejsou registrovány žádné externí moduly.</p>}
        </div>

        <div className="panel" style={{ marginTop: 16 }}>
          <div className="panel-heading"><div><p className="eyebrow">08 / CONFIGURATION MANAGER</p><h3>Konfigurace Runtime</h3></div><span className="tag">{data.settings.length} NASTAVENÍ</span></div>
          <form className="source-tools" onSubmit={(event) => void saveConfig(event)}>
            <h4>ULOŽIT NESECRETNÍ NASTAVENÍ</h4>
            <label htmlFor="kernel-config-key">Klíč</label>
            <input id="kernel-config-key" value={configKey} onChange={(event) => setConfigKey(event.target.value)} placeholder="runtime.max_workers" required maxLength={160} />
            <label htmlFor="kernel-config-value">Hodnota ve formátu JSON</label>
            <textarea id="kernel-config-value" value={configValue} onChange={(event) => setConfigValue(event.target.value)} rows={3} />
            <button className="secondary" type="submit" disabled={busy || !configKey.trim()}>Uložit nastavení</button>
          </form>
          {data.settings.map((setting) => (
            <div className="list-row" key={setting.key}>
              <span><strong>{setting.key}</strong><small>{readable(setting.value)}</small></span>
              <button className="text-button danger-text" onClick={() => {
                if (window.confirm(`Odstranit nastavení ${setting.key}?`)) {
                  void perform(() => api.kernelDeleteConfig(setting.key), "Nastavení bylo odstraněno.");
                }
              }} disabled={busy}>Odstranit</button>
            </div>
          ))}
          {data.settings.length === 0 && <p className="muted">Zatím nejsou uložena žádná nastavení.</p>}
        </div>

        <div className="lower-grid" style={{ marginTop: 16 }}>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">09 / CAPABILITY GOVERNANCE</p><h3>Přehled oprávnění</h3></div></div>
            {Object.entries(data.grants).map(([moduleName, grants]) => <div className="list-row" key={moduleName}><strong>{moduleName}</strong><span>{grants.join(", ") || "Bez oprávnění"}</span></div>)}
            {Object.keys(data.grants).length === 0 && <p className="muted">Nejsou udělena žádná oprávnění.</p>}
          </div>
          <div className="panel">
            <div className="panel-heading"><div><p className="eyebrow">10 / EXECUTION CONTROL</p><h3>Fronta a pracovníci</h3></div></div>
            <RuntimeRow label="Worker pool" value={data.status.worker_pool} />
            <RuntimeRow label="Sandbox" value={data.status.execution} />
            <RuntimeRow label="Obnova při startu" value={data.status.execution_recovery_enabled} />
            <p className="hint">Spuštění pluginu je povoleno pouze přes externí prověřený sandbox, tenant oprávnění a bezpečnostní audit. Pokud sandbox není dostupný, systém spuštění odmítne.</p>
          </div>
        </div>
        <p className="hint">Tlačítka výše volají existující API pro registraci, aktivaci, deaktivaci, odebrání modulů, správu oprávnění a konfigurace. Průběžná telemetrie CPU/RAM, OS vynucení limitů, automatické opravy a prediktivní model nejsou zatím implementovány jako aktivní ovládací funkce.</p>
      </>}
    </section>
  );
}
