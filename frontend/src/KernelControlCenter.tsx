import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type KernelStatus } from "./api";

type KernelModule = { module_id: string; version: string; state: string; dependencies?: string[]; dependency_constraints?: Record<string, string> };
type ConfigItem = { key: string; value: unknown; updated_at?: string };
type InstallationProfile = { name: string; environment: "local" | "development" | "staging" | "production" };
const installationKey = "control_center.installation";
const defaultInstallation: InstallationProfile = { name: "WORLDCORE Kernel", environment: "local" };
type KernelSnapshot = {
  health: Record<string, unknown> | null;
  status: KernelStatus | null;
  modules: KernelModule[];
  settings: ConfigItem[];
  grants: Record<string, string[]>;
  audit: Array<Record<string, unknown>>;
  events: Array<Record<string, unknown>>;
  auditIntegrity: Record<string, unknown> | null;
};
const empty: KernelSnapshot = { health: null, status: null, modules: [], settings: [], grants: {}, audit: [], events: [], auditIntegrity: null };

function pretty(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value, null, 2);
}
function display(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

export default function KernelControlCenter() {
  const [snapshot, setSnapshot] = useState<KernelSnapshot>(empty);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [moduleId, setModuleId] = useState("");
  const [moduleVersion, setModuleVersion] = useState("1.0.0");
  const [dependencies, setDependencies] = useState("");
  const [selectedModule, setSelectedModule] = useState("");
  const [capability, setCapability] = useState("");
  const [configKey, setConfigKey] = useState("");
  const [configValue, setConfigValue] = useState("{}");
  const [activeTab, setActiveTab] = useState<"installation" | "modules" | "access" | "config" | "audit">("installation");
  const [installationName, setInstallationName] = useState(defaultInstallation.name);
  const [installationEnvironment, setInstallationEnvironment] = useState<InstallationProfile["environment"]>(defaultInstallation.environment);
  const [authChecking, setAuthChecking] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaChallenge, setMfaChallenge] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [welcomeComplete, setWelcomeComplete] = useState(() => {
    try { return localStorage.getItem("worldcore.kernel.welcome.complete") === "1"; }
    catch { return false; }
  });
  function beginFirstRun() {
    try { localStorage.setItem("worldcore.kernel.welcome.complete", "1"); } catch { /* Continue for this session if storage is unavailable. */ }
    setWelcomeComplete(true);
  }

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    const results = await Promise.allSettled([
      api.kernelHealth(), api.kernelStatus(), api.modules(), api.kernelConfig(),
      api.kernelCapabilities(), api.kernelAudit(), api.kernelEvents(), api.kernelAuditIntegrity()
    ]);
    const [health, status, modules, config, grants, audit, events, integrity] = results;
    const failed = results.filter((item) => item.status === "rejected");
    const kernelPermissionMissing = failed.some((item) => item.status === "rejected" && item.reason instanceof Error && item.reason.message.toLowerCase().includes("kernel operator permission required"));
    setAccessDenied(kernelPermissionMissing);
    setSnapshot({
      health: health.status === "fulfilled" ? health.value : null,
      status: status.status === "fulfilled" ? status.value : null,
      modules: modules.status === "fulfilled" ? (modules.value.modules as KernelModule[]) : [],
      settings: config.status === "fulfilled" ? config.value.settings : [],
      grants: grants.status === "fulfilled" ? grants.value.grants : {},
      audit: audit.status === "fulfilled" ? audit.value.entries : [],
      events: events.status === "fulfilled" ? events.value.events : [],
      auditIntegrity: integrity.status === "fulfilled" ? integrity.value : null
    });
    if (config.status === "fulfilled") {
      const saved = config.value.settings.find((item) => item.key === installationKey)?.value;
      if (saved && typeof saved === "object" && !Array.isArray(saved)) {
        const profile = saved as Partial<InstallationProfile>;
        setInstallationName(typeof profile.name === "string" ? profile.name : defaultInstallation.name);
        setInstallationEnvironment(profile.environment && ["local", "development", "staging", "production"].includes(profile.environment) ? profile.environment : defaultInstallation.environment);
      } else {
        setInstallationName(defaultInstallation.name);
        setInstallationEnvironment(defaultInstallation.environment);
      }
    }
    if (failed.length) setError(failed.map((item) => item.status === "rejected" ? (item.reason instanceof Error ? item.reason.message : "API request failed") : "").join(" · "));
    setLoading(false);
  }, []);

  useEffect(() => {
    const token = sessionStorage.getItem("worldcore.session.token");
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api.authMe()
      .then(() => { setAuthenticated(true); void refresh(); })
      .catch(() => { sessionStorage.removeItem("worldcore.session.token"); })
      .finally(() => setAuthChecking(false));
  }, [refresh]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy("login");
    try {
      const result = await api.authLogin({ email: email.trim(), password });
      if (result.mfa_required && result.challenge_token) {
        setMfaChallenge(result.challenge_token);
      } else if (result.access_token) {
        sessionStorage.setItem("worldcore.session.token", result.access_token);
        setAuthenticated(true);
        setPassword("");
        window.dispatchEvent(new Event("worldcore:session-updated"));
        await refresh();
      } else {
        throw new Error("Přihlášení nevrátilo platnou relaci.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Přihlášení selhalo.");
    } finally {
      setBusy("");
    }
  }

  async function verifyMfa(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy("mfa");
    try {
      const result = await api.authVerifyMfa({ challenge_token: mfaChallenge, code: mfaCode.trim() });
      sessionStorage.setItem("worldcore.session.token", result.access_token);
      setMfaChallenge("");
      setMfaCode("");
      setPassword("");
      setAuthenticated(true);
      window.dispatchEvent(new Event("worldcore:session-updated"));
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Ověření MFA selhalo.");
    } finally {
      setBusy("");
    }
  }

  async function signOut() {
    try { await api.authLogout(); } catch { /* Local session is cleared even if the server session expired. */ }
    sessionStorage.removeItem("worldcore.session.token");
    setAuthenticated(false);
    setAccessDenied(false);
    setSnapshot(empty);
    window.dispatchEvent(new Event("worldcore:session-updated"));
  }

  async function perform(label: string, action: () => Promise<unknown>): Promise<boolean> {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice("Změna byla potvrzena serverem.");
      await refresh();
      return true;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Operace selhala.");
      return false;
    } finally {
      setBusy("");
    }
  }

  async function registerModule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const id = moduleId.trim();
    if (!id || !moduleVersion.trim()) return;
    const saved = await perform("register", () => api.kernelRegisterModule({
      module_id: id,
      version: moduleVersion.trim(),
      dependencies: dependencies.split(",").map((item) => item.trim()).filter(Boolean),
      dependency_constraints: {}
    }));
    if (saved) {
      setModuleId("");
      setDependencies("");
    }
  }

  async function saveInstallation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const name = installationName.trim();
    if (!name || name.length > 100) { setError("Název instalace musí mít 1 až 100 znaků."); return; }
    await perform("installation", () => api.kernelSetConfig(installationKey, { name, environment: installationEnvironment }));
  }

  async function saveConfig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    let value: unknown;
    try { value = JSON.parse(configValue); }
    catch { setError("Hodnota konfigurace musí být validní JSON."); return; }
    const saved = await perform("config", () => api.kernelSetConfig(configKey.trim(), value));
    if (saved) setConfigKey("");
  }

  async function downloadBackup() {
    setBusy("backup");
    setError("");
    setNotice("");
    try {
      const blob = await api.kernelBackup();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const stamp = new Date().toISOString().replace(/[:.]/g, "-");
      link.href = url;
      link.download = `worldcore-kernel-backup-${stamp}.sqlite3`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Server vytvořil, ověřil a předal zálohu databáze.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Vytvoření zálohy selhalo.");
    } finally {
      setBusy("");
    }
  }

  const status = snapshot.status ?? {};
  const healthy = status.status === "ready" && status.health?.ok === true;
  const checks = (status.health?.checks ?? snapshot.health?.checks ?? {}) as Record<string, Record<string, unknown>>;
  const databaseIntegrity = status.database_integrity ?? {};
  const auditIntegrity = status.audit_integrity ?? snapshot.auditIntegrity ?? {};
  const workerPool = status.worker_pool ?? {};
  const execution = checks.execution ?? {};
  const operationalChecks = Object.entries(checks).filter(([name]) => name !== "execution");

  if (authChecking) return <section className="panel kernel-center"><p className="muted">Ověřuji přihlášení…</p></section>;
  if (!authenticated && !welcomeComplete) return (
    <section className="kernel-welcome" aria-label="První spuštění GLOBALBROKERAI Kernel">
      <header className="kernel-welcome-header">
        <div className="kernel-welcome-brand">GLOBALBROKERAI</div>
        <span className="kernel-welcome-tag">KERNEL X</span>
      </header>
      <div className="kernel-welcome-card">
        <h1>Vítejte v Kernelu</h1>
        <p className="kernel-welcome-lead">Vaše vlastní softwarové jádro je připraveno k prvnímu nastavení.</p>
        <div className="kernel-welcome-visual" aria-hidden="true">
          <div className="kernel-welcome-ring" />
        </div>
        <h2>První spuštění</h2>
        <ol className="kernel-welcome-steps">
          <li>Ověření zakoupené licence</li>
          <li>Výběr jazyka a země</li>
          <li>Vytvoření hlavního administrátorského účtu</li>
          <li>Nastavení zabezpečení</li>
          <li>Kontrola a spuštění Kernelu</li>
        </ol>
        <button className="kernel-welcome-start" type="button" onClick={beginFirstRun}>Zahájit nastavení</button>
        <p className="kernel-welcome-footnote">Samostatná instalace · Vlastní prostředí · Ověření licence</p>
      </div>
      <footer className="kernel-welcome-footer">GLOBALBROKERAI – WORLD CORE X</footer>
    </section>
  );

  if (!authenticated) return (
    <section id="kernel-admin" className="panel kernel-center kernel-login">
      <div className="panel-heading"><div><p className="eyebrow">SECURE ADMINISTRATION</p><h2>Přihlášení operátora Kernelu</h2><p className="muted">Administrace vyžaduje platnou účetní relaci a povolení WORLDCORE_KERNEL_ADMINS.</p></div></div>
      {error && <div className="alert" role="alert">{error}</div>}
      {mfaChallenge ? (
        <form className="kernel-login-form" onSubmit={(event) => void verifyMfa(event)}>
          <label htmlFor="kernel-mfa-code">Jednorázový MFA kód</label>
          <input id="kernel-mfa-code" value={mfaCode} onChange={(event) => setMfaCode(event.target.value)} autoComplete="one-time-code" required />
          <button className="primary" type="submit" disabled={busy === "mfa"}>{busy === "mfa" ? "Ověřuji…" : "Ověřit a pokračovat"}</button>
        </form>
      ) : (
        <form className="kernel-login-form" onSubmit={(event) => void signIn(event)}>
          <label htmlFor="kernel-login-email">E-mail</label>
          <input id="kernel-login-email" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required />
          <label htmlFor="kernel-login-password">Heslo</label>
          <input id="kernel-login-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required />
          <button className="primary" type="submit" disabled={busy === "login"}>{busy === "login" ? "Přihlašuji…" : "Přihlásit se"}</button>
        </form>
      )}
    </section>
  );

  if (authenticated && accessDenied) return (
    <section id="kernel-admin" className="panel kernel-center kernel-login" aria-label="Kernel operator access denied">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">SECURE ADMINISTRATION</p>
          <h2>Účet je přihlášen, ale nemá oprávnění operátora Kernelu</h2>
          <p className="muted">Server odmítl administrátorský přístup (403). Přidej ID tohoto účtu do WORLDCORE_KERNEL_ADMINS na serveru. Přístup se neuděluje automaticky pouhým přihlášením.</p>
        </div>
      </div>
      <div className="alert" role="alert">Kernel operator permission required</div>
      <button className="secondary" type="button" onClick={() => void signOut()}>Odhlásit účet</button>
    </section>
  );

  return (
    <section id="kernel-admin" className="panel kernel-center" aria-label="Kernel Control Center">
      <div className="panel-heading kernel-heading">
        <div><p className="eyebrow">WORLDCORE / SYSTEM LAYER</p><h2>Kernel Control Center</h2><p className="muted">Řízení jádra, modulů, oprávnění, konfigurace a auditní stopy.</p></div>
        <div className="kernel-heading-actions">
          <span className={healthy ? "status-good" : "status-bad"}>{loading ? "NAČÍTÁNÍ" : healthy ? "CORE HEALTHY" : "CORE CHECK REQUIRED"}</span>
          <button className="secondary" onClick={() => void refresh()} disabled={loading || !!busy}>Obnovit</button>
          <button className="secondary" onClick={() => void signOut()}>Odhlásit</button>
        </div>
      </div>

      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <div className="kernel-notice" role="status">{notice}</div>}

      <div className="kernel-overview">
        <article><span>STAV JÁDRA</span><strong className={healthy ? "status-good" : "status-bad"}>{display(status.status ?? snapshot.health?.status ?? "unknown").toUpperCase()}</strong></article>
        <article><span>MODULY</span><strong>{snapshot.modules.length}</strong></article>
        <article><span>AKTIVNÍ MODULY</span><strong>{snapshot.modules.filter((item) => item.state === "enabled").length}</strong></article>
        <article><span>CAPABILITY GRANTS</span><strong>{Object.values(snapshot.grants).reduce((sum, items) => sum + items.length, 0)}</strong></article>
      </div>

      <div className="kernel-health-grid">
        <div className="kernel-health-card"><div className="kernel-subhead"><strong>SQLite databáze</strong><span className={databaseIntegrity.ok === true ? "status-good" : "status-bad"}>{databaseIntegrity.ok === true ? "VALID" : "CHECK"}</span></div><p>{display(databaseIntegrity.message ?? databaseIntegrity.status ?? "Databázová integrita zatím není dostupná.")}</p></div>
        <div className="kernel-health-card"><div className="kernel-subhead"><strong>Auditní řetězec</strong><span className={auditIntegrity.ok === true ? "status-good" : "status-bad"}>{auditIntegrity.ok === true ? "VALID" : "CHECK"}</span></div><p>{display(auditIntegrity.message ?? auditIntegrity.status ?? "Audit integrity status")}</p></div>
        <div className="kernel-health-card"><div className="kernel-subhead"><strong>Plugin execution</strong><span className="status-bad">{display(execution.mode ?? "unknown").toUpperCase()}</span></div><p>Izolace OS není automaticky považována za ověřenou. Metadata kernelu mohou fungovat samostatně.</p></div>
        <div className="kernel-health-card"><div className="kernel-subhead"><strong>Worker pool</strong><span>{display(workerPool.pending ?? 0)} / {display(workerPool.max_pending ?? "—")} pending</span></div><p>Fronta: {display(workerPool.queued ?? 0)} · Běží: {display(workerPool.running ?? 0)} · Pracovníci: {display(workerPool.max_workers ?? "—")}</p><p>Odmítnuto – kapacita: {display(workerPool.rejected_capacity ?? 0)} · tenant limit: {display(workerPool.rejected_tenant ?? 0)}</p><p>Režim vykonávání: {display(status.execution ?? "unknown")}</p>
          <p>Celkový stav: <strong className={status.status === "ready" ? "status-good" : "status-bad"}>{display(status.status ?? "unknown").toUpperCase()}</strong></p></div>
      </div>

      <div className="kernel-operational-checks">
        <div className="kernel-subhead"><strong>Provozní kontroly</strong><span>{operationalChecks.filter(([, value]) => value.ok === true).length} / {operationalChecks.length} v pořádku</span></div>
        <div className="kernel-check-list">
          {operationalChecks.map(([name, value]) => <div className="kernel-check-row" key={name}>
            <strong>{name.replaceAll("_", " ")}</strong>
            <span className={value.ok === true ? "status-good" : "status-bad"}>{value.ok === true ? "OK" : "CHECK"}</span>
            <small>{Object.entries(value).filter(([key]) => key !== "ok").map(([key, item]) => `${key}: ${display(item)}`).join(" · ")}</small>
          </div>)}
          {operationalChecks.length === 0 && <p className="muted">Kontroly zatím nejsou načtené.</p>}
        </div>
      </div>

      <div className="kernel-tabs" role="tablist" aria-label="Kernel administration">
        <button className={activeTab === "installation" ? "active" : ""} onClick={() => setActiveTab("installation")}>Instalace</button>
        <button className={activeTab === "modules" ? "active" : ""} onClick={() => setActiveTab("modules")}>Moduly</button>
        <button className={activeTab === "access" ? "active" : ""} onClick={() => setActiveTab("access")}>Oprávnění</button>
        <button className={activeTab === "config" ? "active" : ""} onClick={() => setActiveTab("config")}>Konfigurace</button>
        <button className={activeTab === "audit" ? "active" : ""} onClick={() => setActiveTab("audit")}>Audit a události</button>
      </div>

      {activeTab === "installation" && <div className="kernel-tab-content">
        <div className="kernel-health-card">
          <div className="kernel-subhead"><strong>Identita této instalace</strong><span className="status-good">LOKÁLNÍ KONFIGURACE</span></div>
          <p>Grafické rozhraní je společné pro všechny distribuce Kernelu. Tento profil se ukládá do databáze právě této instalace, nikoli do GitHubu ani do databází jiných zákazníků.</p>
        </div>
        <div className="kernel-health-card">
          <div className="kernel-subhead"><strong>Databázová záloha</strong><span className="status-good">OVĚŘENÍ NA SERVERU</span></div>
          <p>Vytvoří konzistentní SQLite zálohu běžící instalace. Server před stažením ověří integritu databáze, cizí klíče a auditní řetězec. Akce se zapíše do auditu Kernelu.</p>
          <button className="primary" type="button" onClick={() => void downloadBackup()} disabled={!!busy || loading}>
            {busy === "backup" ? "Vytvářím a ověřuji…" : "Vytvořit a stáhnout zálohu"}
          </button>
        </div>
        <form className="kernel-form kernel-installation-form" onSubmit={(event) => void saveInstallation(event)}>
          <div><label htmlFor="kernel-installation-name">Název instalace</label><input id="kernel-installation-name" value={installationName} onChange={(event) => setInstallationName(event.target.value)} maxLength={100} required placeholder="Např. WORLDCORE – firma A" /></div>
          <div><label htmlFor="kernel-installation-environment">Prostředí</label><select id="kernel-installation-environment" value={installationEnvironment} onChange={(event) => setInstallationEnvironment(event.target.value as InstallationProfile["environment"])}><option value="local">Lokální</option><option value="development">Vývojové</option><option value="staging">Testovací</option><option value="production">Produkční</option></select></div>
          <button className="primary" type="submit" disabled={!!busy || !installationName.trim()}>{busy === "installation" ? "Ukládám…" : "Uložit profil instalace"}</button>
        </form>
        <div className="kernel-health-grid">
          <div className="kernel-health-card"><strong>Zdrojový kód</strong><p>Společná verze distribuovaná z repozitáře.</p></div>
          <div className="kernel-health-card"><strong>Databáze a audit</strong><p>Samostatné pro tuto instalaci a její provozovatele.</p></div>
          <div className="kernel-health-card"><strong>Účty a oprávnění</strong><p>Řízené místní autentizací a seznamem WORLDCORE_KERNEL_ADMINS.</p></div>
        </div>
      </div>}

      {activeTab === "modules" && <div className="kernel-tab-content">
        <form className="kernel-form" onSubmit={(event) => void registerModule(event)}>
          <div><label htmlFor="kernel-module-id">ID modulu</label><input id="kernel-module-id" value={moduleId} onChange={(event) => setModuleId(event.target.value)} placeholder="example.analytics" required maxLength={100} /></div>
          <div><label htmlFor="kernel-module-version">Verze</label><input id="kernel-module-version" value={moduleVersion} onChange={(event) => setModuleVersion(event.target.value)} required maxLength={100} /></div>
          <div><label htmlFor="kernel-module-deps">Závislosti (oddělené čárkou)</label><input id="kernel-module-deps" value={dependencies} onChange={(event) => setDependencies(event.target.value)} placeholder="core.storage, core.events" /></div>
          <button className="primary" type="submit" disabled={!!busy || !moduleId.trim()}>{busy === "register" ? "Registruji…" : "Registrovat modul"}</button>
        </form>
        <div className="kernel-module-list">
          {snapshot.modules.length === 0 ? <p className="muted">{loading ? "Načítám moduly…" : "Žádné registrované moduly."}</p> : snapshot.modules.map((item) => <article className="kernel-module" key={item.module_id}>
            <div className="kernel-module-main"><strong>{item.module_id}</strong><span>{item.version} · {item.state}</span>{item.dependencies?.length ? <small>Závislosti: {item.dependencies.join(", ")}</small> : null}</div>
            <div className="kernel-actions">
              {item.state === "enabled" ? <button className="secondary" disabled={!!busy} onClick={() => void perform(item.module_id, () => api.kernelDisableModule(item.module_id))}>Vypnout</button> : <button className="secondary" disabled={!!busy} onClick={() => void perform(item.module_id, () => api.kernelEnableModule(item.module_id))}>Zapnout</button>}
              <button className="kernel-danger" disabled={!!busy || item.state === "enabled"} onClick={() => { if (window.confirm(`Odebrat modul ${item.module_id}?`)) void perform(item.module_id, () => api.kernelUnregisterModule(item.module_id)); }}>Odebrat</button>
            </div>
          </article>)}
        </div>
      </div>}

      {activeTab === "access" && <div className="kernel-tab-content">
        <form className="kernel-form kernel-access-form" onSubmit={(event) => { event.preventDefault(); if (selectedModule && capability.trim()) void perform("grant", () => api.kernelGrantCapability(selectedModule, capability.trim())); }}>
          <div><label htmlFor="kernel-access-module">Modul</label><select id="kernel-access-module" value={selectedModule} onChange={(event) => setSelectedModule(event.target.value)}><option value="">Vyber modul</option>{snapshot.modules.map((item) => <option key={item.module_id} value={item.module_id}>{item.module_id}</option>)}</select></div>
          <div><label htmlFor="kernel-capability">Capability</label><input id="kernel-capability" value={capability} onChange={(event) => setCapability(event.target.value)} placeholder="data.read" required /></div>
          <button className="primary" type="submit" disabled={!!busy || !selectedModule || !capability.trim()}>Přidělit oprávnění</button>
        </form>
        <div className="kernel-module-list">{Object.entries(snapshot.grants).map(([id, values]) => <article className="kernel-module" key={id}><div className="kernel-module-main"><strong>{id}</strong><div className="chips">{values.map((value) => <span className="chip" key={value}>{value}<button className="chip-remove" title={`Odebrat ${value}`} onClick={() => void perform("revoke", () => api.kernelRevokeCapability(id, value))}>×</button></span>)}</div></div></article>)}{Object.keys(snapshot.grants).length === 0 && <p className="muted">Žádná oprávnění nejsou přidělena.</p>}</div>
      </div>}

      {activeTab === "config" && <div className="kernel-tab-content">
        <form className="kernel-form kernel-config-form" onSubmit={(event) => void saveConfig(event)}>
          <div><label htmlFor="kernel-config-key">Klíč konfigurace</label><input id="kernel-config-key" value={configKey} onChange={(event) => setConfigKey(event.target.value)} placeholder="runtime.log_level" required /></div>
          <div><label htmlFor="kernel-config-value">Hodnota (JSON)</label><textarea id="kernel-config-value" rows={3} value={configValue} onChange={(event) => setConfigValue(event.target.value)} /></div>
          <button className="primary" type="submit" disabled={!!busy || !configKey.trim()}>Uložit nastavení</button>
        </form>
        <p className="hint">Toto úložiště přijímá pouze omezená JSON nastavení. Hesla, tokeny a přihlašovací údaje do něj nepatří.</p>
        <div className="kernel-config-list">{snapshot.settings.map((item) => <article className="kernel-config-item" key={item.key}><div><strong>{item.key}</strong><pre>{pretty(item.value)}</pre></div><button className="kernel-danger" disabled={!!busy} onClick={() => void perform("delete-config", () => api.kernelDeleteConfig(item.key))}>Smazat</button></article>)}{snapshot.settings.length === 0 && <p className="muted">Konfigurace zatím neobsahuje žádná nastavení.</p>}</div>
      </div>}

      {activeTab === "audit" && <div className="kernel-tab-content kernel-audit-grid">
        <div><h3>Auditní záznamy</h3>{snapshot.audit.slice(0, 30).map((item, index) => <pre className="kernel-json-row" key={String(item.event_id ?? item.audit_id ?? index)}>{pretty(item)}</pre>)}{snapshot.audit.length === 0 && <p className="muted">Bez auditních záznamů.</p>}</div>
        <div><h3>Události Kernelu</h3>{snapshot.events.slice(0, 30).map((item, index) => <pre className="kernel-json-row" key={String(item.event_id ?? index)}>{pretty(item)}</pre>)}{snapshot.events.length === 0 && <p className="muted">Bez událostí.</p>}</div>
      </div>}
    </section>
  );
}
