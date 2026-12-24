import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { api, setApiAccessToken, type MissionContract } from "./api";

type Organization = { organization_id: string; name: string; role?: string };
type TenantPlugin = { plugin_id: string; version: string; description: string; permissions: string[]; granted_permissions: string[] };
type PackageVersion = { version: string; status?: string; sha256?: string };
type Receipt = { receipt_id: string; occurred_at: string; mission_id: string; event_type: string; receipt_hash: string; details: Record<string, unknown> };

export default function TenantRuntimePanel() {
  const [account, setAccount] = useState<{ user_id: string; email: string; display_name: string } | null>(null);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [plugins, setPlugins] = useState<TenantPlugin[]>([]);
  const [packages, setPackages] = useState<PackageVersion[]>([]);
  const [missions, setMissions] = useState<MissionContract[]>([]);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [evidenceValid, setEvidenceValid] = useState<boolean | null>(null);
  const [currentRole, setCurrentRole] = useState<"owner" | "admin" | "member" | "viewer" | null>(null);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [registerMode, setRegisterMode] = useState(false);
  const [organizationName, setOrganizationName] = useState("");
  const [pluginId, setPluginId] = useState("");
  const [version, setVersion] = useState("");
  const [permission, setPermission] = useState("");
  const [purpose, setPurpose] = useState("Provést pouze výslovně povolenou akci pluginu.");
  const [missionId, setMissionId] = useState("");
  const [action, setAction] = useState("records.list");
  const [payloadText, setPayloadText] = useState("{}");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selectedPlugin = useMemo(() => plugins.find((item) => item.plugin_id === pluginId) ?? null, [plugins, pluginId]);

  const loadOrganizations = useCallback(async () => {
    const response = await api.organizations();
    setOrganizations(response.organizations);
    setOrganizationId((current) => current && response.organizations.some((item) => item.organization_id === current)
      ? current : response.organizations[0]?.organization_id ?? "");
  }, []);

  const loadWorkspace = useCallback(async (id: string) => {
    if (!id) return;
    const [pluginResponse, missionResponse, evidenceResponse, memberResponse] = await Promise.all([
      api.tenantPlugins(id), api.tenantMissions(id), api.tenantMissionEvidence(id), api.organizationMembers(id)
    ]);
    setPlugins(pluginResponse.plugins);
    setMissions(missionResponse.missions);
    setReceipts(evidenceResponse.receipts);
    setEvidenceValid(evidenceResponse.verification.valid);
    setCurrentRole(memberResponse.members.find((member) => member.user_id === account?.user_id)?.role ?? null);
    const nextPluginId = pluginResponse.plugins.some((item) => item.plugin_id === pluginId)
      ? pluginId : pluginResponse.plugins[0]?.plugin_id ?? "";
    setPluginId(nextPluginId);
    setMissionId((current) => current && missionResponse.missions.some((item) =>
      item.mission_id === current && item.module_id === nextPluginId && item.status === "active")
      ? current : missionResponse.missions.find((item) =>
        item.status === "active" && item.module_id === nextPluginId)?.mission_id ?? "");
  }, [account?.user_id, pluginId]);

  useEffect(() => {
    if (!window.sessionStorage.getItem("worldcore_access_token")) return;
    void api.currentAccount().then(async (user) => {
      setAccount(user);
      await loadOrganizations();
    }).catch(() => {
      setApiAccessToken(null);
      setAccount(null);
    });
  }, [loadOrganizations]);

  useEffect(() => {
    if (!organizationId) {
      setPlugins([]);
      setMissions([]);
      setReceipts([]);
      return;
    }
    void loadWorkspace(organizationId).catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "Tenant workspace could not be loaded");
    });
  }, [organizationId, loadWorkspace]);

  useEffect(() => {
    if (!organizationId || !pluginId) {
      setPackages([]);
      return;
    }
    void api.tenantPluginPackages(organizationId, pluginId).then((response) => {
      setPackages(response.packages);
      setVersion((current) => current && response.packages.some((item) => item.version === current)
        ? current : response.packages[0]?.version ?? "");
    }).catch(() => setPackages([]));
  }, [organizationId, pluginId]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (registerMode) {
        await api.registerAccount({ email, display_name: displayName, password });
      }
      const logged = await api.loginAccount({ email, password });
      setApiAccessToken(logged.access_token);
      setAccount(logged.user);
      await loadOrganizations();
      setNotice("Účet je přihlášen.");
      setPassword("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Přihlášení selhalo");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    try { await api.logoutAccount(); } catch { /* The local session is cleared even if the server session expired. */ }
    setApiAccessToken(null);
    setAccount(null);
    setOrganizations([]);
    setOrganizationId("");
    setPlugins([]);
    setMissions([]);
    setReceipts([]);
    setBusy(false);
  }

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await api.createOrganization(organizationName.trim());
      setOrganizationName("");
      await loadOrganizations();
      setOrganizationId(created.organization_id);
      setNotice("Organizace byla vytvořena.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Organizaci se nepodařilo vytvořit");
    } finally { setBusy(false); }
  }

  async function createMission(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organizationId || !selectedPlugin || !permission) return;
    setBusy(true);
    setError("");
    try {
      const mission = await api.createTenantPluginMission(organizationId, {
        module_id: selectedPlugin.plugin_id,
        purpose: purpose.trim(),
        capabilities: [permission],
        expires_at: new Date(Date.now() + 60 * 60 * 1000).toISOString(),
        max_steps: 5,
        max_cost_units: 0,
        max_impact_units: 0
      });
      setMissionId(mission.mission_id);
      await loadWorkspace(organizationId);
      setNotice("Tenant Mission Contract byl vytvořen.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Vytvoření kontraktu selhalo");
    } finally { setBusy(false); }
  }

  async function executePlugin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const mission = missions.find((item) => item.mission_id === missionId);
    if (!organizationId || !selectedPlugin || !mission || !version || !permission) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const input = JSON.parse(payloadText) as Record<string, unknown>;
      const response = await api.executeTenantPlugin(organizationId, selectedPlugin.plugin_id, {
        mission_id: mission.mission_id,
        version,
        permission,
        action: action.trim(),
        payload: input
      });
      setResult(response as unknown as Record<string, unknown>);
      await loadWorkspace(organizationId);
      setNotice("Runtime vrátil výsledek.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Spuštění pluginu selhalo");
    } finally { setBusy(false); }
  }

  async function revokeMission(id: string) {
    setBusy(true);
    setError("");
    try {
      await api.revokeTenantMission(organizationId, id);
      await loadWorkspace(organizationId);
      setNotice("Mission Contract byl odvolán.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Odvolání kontraktu selhalo");
    } finally { setBusy(false); }
  }

  return (
    <section className="panel tenant-runtime-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">TENANT RUNTIME / OMEGA GOVERNANCE</p><h2>Organizační plugin runtime</h2></div>
        <span className="tag">FAIL-CLOSED</span>
      </div>
      <p className="muted">Správa tenant kontraktů, oprávnění, spuštění pluginu a důkazů. Spuštění vyžaduje instalovaný balíček a nakonfigurovaný externí sandbox launcher.</p>
      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <p className="status-good" role="status">{notice}</p>}
      {!account ? (
        <form onSubmit={authenticate}>
          <div className="field-row">
            <div><label htmlFor="tenant-email">E-mail</label><input id="tenant-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></div>
            <div><label htmlFor="tenant-password">Heslo</label><input id="tenant-password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={registerMode ? 12 : 1} required /></div>
          </div>
          {registerMode && <label>Jméno <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} required /></label>}
          <div className="button-row">
            <button className="primary" type="submit" disabled={busy}>{busy ? "Pracuji…" : registerMode ? "Vytvořit účet a přihlásit" : "Přihlásit"}</button>
            <button className="secondary" type="button" onClick={() => setRegisterMode((value) => !value)}>{registerMode ? "Mám účet" : "Vytvořit účet"}</button>
          </div>
          <p className="hint">Přístupový token zůstává pouze v aktuální relaci prohlížeče.</p>
        </form>
      ) : (
        <>
          <div className="list-row"><strong>{account.display_name}</strong><span>{account.email} · {currentRole ?? "role unknown"} · <button className="text-button" type="button" onClick={() => void logout()}>Odhlásit</button></span></div>
          <div className="field-row">
            <div><label htmlFor="tenant-org">Organizace</label><select id="tenant-org" value={organizationId} onChange={(event) => setOrganizationId(event.target.value)}><option value="">Vyber organizaci</option>{organizations.map((item) => <option key={item.organization_id} value={item.organization_id}>{item.name}</option>)}</select></div>
            <form onSubmit={createOrganization}><label htmlFor="tenant-new-org">Nová organizace</label><input id="tenant-new-org" value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} placeholder="Název organizace" required /><button className="secondary" type="submit" disabled={busy}>Vytvořit</button></form>
          </div>
          {organizationId && (
            <>
              <div className="subheading">Mission Contract</div>
              <form onSubmit={createMission}>
                <div className="field-row">
                  <div><label htmlFor="tenant-plugin">Plugin</label><select id="tenant-plugin" value={pluginId} onChange={(event) => { const nextPlugin = event.target.value; setPluginId(nextPlugin); setPermission(""); setMissionId(missions.find((item) => item.status === "active" && item.module_id === nextPlugin)?.mission_id ?? ""); }}><option value="">Vyber plugin</option>{plugins.map((item) => <option key={item.plugin_id} value={item.plugin_id}>{item.plugin_id} · {item.version}</option>)}</select></div>
                  <div><label htmlFor="tenant-permission">Udělené oprávnění</label><select id="tenant-permission" value={permission} onChange={(event) => setPermission(event.target.value)}><option value="">Vyber oprávnění</option>{(selectedPlugin?.granted_permissions ?? []).map((item) => <option key={item} value={item}>{item}</option>)}</select></div>
                </div>
                <label htmlFor="tenant-purpose">Účel kontraktu</label><input id="tenant-purpose" value={purpose} onChange={(event) => setPurpose(event.target.value)} required maxLength={4000} />
                <button className="primary" type="submit" disabled={busy || !selectedPlugin || !permission}>Vytvořit tenant Mission Contract</button>
              </form>
              <div className="subheading">Aktivní kontrakty</div>
              {missions.length ? missions.map((item) => (
                <div className="list-row" key={item.mission_id}>
                  <div><strong>{item.module_id}</strong><small>{item.purpose} · {item.used_steps}/{item.max_steps} kroků</small></div>
                  <span>{item.status} {item.status === "active" && (currentRole === "owner" || currentRole === "admin") && <button className="text-button" type="button" disabled={busy} onClick={() => void revokeMission(item.mission_id)}>Odvolat</button>}</span>
                </div>
              )) : <p className="muted">V této organizaci zatím nejsou žádné kontrakty.</p>}
              <div className="subheading">Spuštění tenant pluginu</div>
              <form onSubmit={executePlugin}>
                <div className="field-row">
                  <div><label htmlFor="tenant-mission">Mission Contract</label><select id="tenant-mission" value={missionId} onChange={(event) => setMissionId(event.target.value)}><option value="">Vyber aktivní kontrakt</option>{missions.filter((item) => item.status === "active" && item.module_id === pluginId).map((item) => <option key={item.mission_id} value={item.mission_id}>{item.module_id} · {item.purpose.slice(0, 48)}</option>)}</select></div>
                  <div><label htmlFor="tenant-version">Instalovaná verze</label><select id="tenant-version" value={version} onChange={(event) => setVersion(event.target.value)}><option value="">Vyber verzi</option>{packages.map((item) => <option key={item.version} value={item.version}>{item.version}</option>)}</select></div>
                </div>
                <div className="field-row">
                  <div><label htmlFor="tenant-action">Akce</label><input id="tenant-action" value={action} onChange={(event) => setAction(event.target.value)} required /></div>
                  <div><label htmlFor="tenant-exec-permission">Oprávnění</label><select id="tenant-exec-permission" value={permission} onChange={(event) => setPermission(event.target.value)}><option value="">Vyber oprávnění</option>{(selectedPlugin?.granted_permissions ?? []).map((item) => <option key={item} value={item}>{item}</option>)}</select></div>
                </div>
                <label htmlFor="tenant-payload">JSON vstup</label><textarea id="tenant-payload" rows={3} value={payloadText} onChange={(event) => setPayloadText(event.target.value)} />
                <button className="primary" type="submit" disabled={busy || !missionId || !version || !permission}>Spustit v tenant runtime</button>
              </form>
              {result && <div className="status-list"><p className="hint">Poznámka: použití launcheru potvrzuje předání procesu externímu spouštěči; samo o sobě nepotvrzuje ověřenou izolaci operačního systému.</p>
                <div className="list-row"><strong>Spuštění</strong><span>{String(result.executed)}</span></div>
                <div className="list-row"><strong>Sandbox launcher použit</strong><span>{String(result.sandbox_launcher_used)}</span></div>
                <div className="list-row"><strong>OS izolace ověřena</strong><span>{String(result.os_isolation_verified)}</span></div>
                <pre className="evidence-json">{JSON.stringify(result.output ?? result, null, 2)}</pre>
              </div>}
              <div className="subheading">Důkazní řetězec organizace</div>
              <div className="list-row"><strong>Integrita SHA-256</strong><span>{evidenceValid === null ? "—" : evidenceValid ? "OVĚŘENO" : "CHYBA"}</span></div>
              {receipts.slice(0, 8).map((receipt) => <div className="list-row" key={receipt.receipt_id}><strong>{receipt.event_type}</strong><span>{new Date(receipt.occurred_at).toLocaleString()}</span></div>)}
            </>
          )}
        </>
      )}
    </section>
  );
}
