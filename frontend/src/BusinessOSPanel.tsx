import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import "./BusinessOSPanel.css";
import BusinessFinancePanel from "./BusinessFinancePanel";
import BusinessCRMPanel from "./BusinessCRMPanel";
import ProjectCalendarPanel from "./ProjectCalendarPanel";
import CustomerAcquisitionPanel from "./CustomerAcquisitionPanel";

type Organization = { organization_id: string; name: string; created_at?: string };
type BusinessRecord = {
  resource_id: string; tenant_id: string; resource_type: string; name: string;
  description: string; status: string; data: Record<string, unknown>; version: number;
  created_at: string; updated_at: string;
};
type Account = { user_id: string; email: string; display_name: string };

const resources = [
  ["business_profiles", "Firemní profil"], ["customers", "Zákazníci"], ["contacts", "Kontakty"],
  ["leads", "Potenciální zákazníci"], ["acquisition", "Získávání zákazníků"], ["opportunities", "Obchodní příležitosti"],
  ["projects", "Projekty"], ["tasks", "Úkoly"], ["calendar_events", "Kalendář"],
  ["products_services", "Produkty a služby"], ["quotes", "Nabídky"], ["orders", "Objednávky"],
  ["invoices", "Faktury"], ["expenses", "Výdaje"], ["budgets", "Rozpočty"],
  ["vendors", "Dodavatelé"], ["purchase_orders", "Nákupní objednávky"],
  ["inventory_items", "Skladové položky"], ["documents", "Dokumenty"],
  ["contracts", "Smlouvy"], ["workflows", "Workflow"]
] as const;

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function call<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(baseUrl + path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...init?.headers }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Požadavek selhal (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export default function BusinessOSPanel() {
  const [token, setToken] = useState("");
  const [account, setAccount] = useState<Account | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [registerName, setRegisterName] = useState("");
  const [registerMode, setRegisterMode] = useState(false);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [newOrganization, setNewOrganization] = useState("");
  const [resourceType, setResourceType] = useState<string>("customers");
  const [records, setRecords] = useState<BusinessRecord[]>([]);
  const [selected, setSelected] = useState<BusinessRecord | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState("");
  const [dataJson, setDataJson] = useState("{}");
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const resourceLabel = useMemo(() => resources.find(([key]) => key === resourceType)?.[1] ?? resourceType, [resourceType]);

  const loadOrganizations = useCallback(async (activeToken: string) => {
    const me = await call<Account>("/auth/me", activeToken);
    const result = await call<{ organizations: Organization[] }>("/organizations", activeToken);
    setAccount(me);
    setOrganizations(result.organizations);
    setOrganizationId(current => current && result.organizations.some(org => org.organization_id === current)
      ? current : result.organizations[0]?.organization_id ?? "");
  }, []);

  const loadRecords = useCallback(async () => {
    if (!token || !organizationId) { setRecords([]); return; }
    const params = new URLSearchParams({ limit: "100", offset: "0" });
    if (query.trim()) params.set("q", query.trim());
    const result = await call<{ records: BusinessRecord[] }>(
      `/organizations/${encodeURIComponent(organizationId)}/business/${encodeURIComponent(resourceType)}?${params}`, token
    );
    setRecords(result.records);
  }, [token, organizationId, resourceType, query]);

  useEffect(() => {
    if (!token || !organizationId) return;
    if (["invoices", "projects", "tasks", "calendar_events", "customers", "contacts", "leads", "acquisition"].includes(resourceType)) { setRecords([]); return; }
    let active = true;
    void call<{ records: BusinessRecord[] }>(
      `/organizations/${encodeURIComponent(organizationId)}/business/${encodeURIComponent(resourceType)}?limit=100`, token
    ).then(result => { if (active) setRecords(result.records); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení záznamů selhalo"); });
    return () => { active = false; };
  }, [token, organizationId, resourceType]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      if (registerMode) {
        await fetch(baseUrl + "/auth/register", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: email.trim(), display_name: registerName.trim(), password })
        }).then(async response => {
          if (!response.ok) {
            const body = await response.json().catch(() => null) as { detail?: string } | null;
            throw new Error(body?.detail ?? `Registrace selhala (${response.status})`);
          }
          return response.json();
        });
      }
      const result = await fetch(baseUrl + "/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password })
      }).then(async response => {
        if (!response.ok) {
          const body = await response.json().catch(() => null) as { detail?: string } | null;
          throw new Error(body?.detail ?? `Přihlášení selhalo (${response.status})`);
        }
        return response.json() as Promise<{ access_token: string }>;
      });
      setToken(result.access_token);
      await loadOrganizations(result.access_token);
      setPassword("");
      setNotice("Účet je přihlášen. Přístup k firemním datům se řídí oprávněními organizace.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Přihlášení selhalo"); }
    finally { setBusy(false); }
  }

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!newOrganization.trim()) return;
    setBusy(true); setError("");
    try {
      const org = await call<Organization>("/organizations", token, {
        method: "POST", body: JSON.stringify({ name: newOrganization.trim() })
      });
      setNewOrganization("");
      await loadOrganizations(token);
      setOrganizationId(org.organization_id);
      setNotice("Organizace byla vytvořena.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření organizace selhalo"); }
    finally { setBusy(false); }
  }

  function beginCreate() {
    setSelected(null); setName(""); setDescription(""); setStatus(""); setDataJson("{}");
  }
  function beginEdit(record: BusinessRecord) {
    setSelected(record); setName(record.name); setDescription(record.description);
    setStatus(record.status); setDataJson(JSON.stringify(record.data ?? {}, null, 2));
  }

  async function saveRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      let data: Record<string, unknown>;
      try {
        const parsed: unknown = JSON.parse(dataJson);
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("JSON musí být objekt.");
        data = parsed as Record<string, unknown>;
      } catch (reason) { throw new Error(reason instanceof Error ? reason.message : "Neplatný JSON."); }
      const payload = { name: name.trim(), description, ...(status ? { status } : {}), data };
      const path = `/organizations/${encodeURIComponent(organizationId)}/business/${encodeURIComponent(resourceType)}`;
      if (selected) {
        await call<BusinessRecord>(path + "/" + encodeURIComponent(selected.resource_id), token, {
          method: "PATCH", body: JSON.stringify({ ...payload, expected_version: selected.version })
        });
        setNotice("Záznam byl aktualizován.");
      } else {
        await call<BusinessRecord>(path, token, { method: "POST", body: JSON.stringify(payload) });
        setNotice("Záznam byl vytvořen.");
      }
      beginCreate(); await loadRecords();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Uložení selhalo"); }
    finally { setBusy(false); }
  }

  async function archiveRecord(record: BusinessRecord) {
    if (!window.confirm(`Archivovat „${record.name}“?`)) return;
    setBusy(true); setError("");
    try {
      await call<BusinessRecord>(
        `/organizations/${encodeURIComponent(organizationId)}/business/${encodeURIComponent(resourceType)}/${encodeURIComponent(record.resource_id)}/archive`,
        token, { method: "POST", body: JSON.stringify({ expected_version: record.version }) }
      );
      if (selected?.resource_id === record.resource_id) beginCreate();
      setNotice("Záznam byl archivován."); await loadRecords();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Archivace selhala"); }
    finally { setBusy(false); }
  }

  async function logout() {
    try { await call("/auth/logout", token, { method: "POST" }); } catch { /* Expired sessions are cleared locally. */ }
    setToken(""); setAccount(null); setOrganizations([]); setOrganizationId(""); setRecords([]); setSelected(null);
  }

  return (
    <section className="business-os" aria-label="WORLD BUSINESS OS">
      <div className="business-os-heading">
        <div><p className="business-os-kicker">ETAPA 04 · ORGANIZAČNÍ PRACOVNÍ PROSTŘEDÍ</p><h2>WORLD BUSINESS OS</h2>
          <p>Jedno firemní prostředí pro zákazníky, obchod, projekty, finance a provoz.</p></div>
        {account && <div className="business-os-account"><span>{account.display_name || account.email}</span><button type="button" onClick={() => void logout()}>Odhlásit</button></div>}
      </div>
      {error && <div className="business-os-alert" role="alert">{error}</div>}
      {notice && <div className="business-os-notice" role="status">{notice}</div>}
      {!token ? (
        <form className="business-os-auth" onSubmit={authenticate}>
          <div><h3>{registerMode ? "Vytvořit účet" : "Přihlášení do firemního prostředí"}</h3>
            <p>Používá existující účet WORLD CORE X. Přístupový token zůstává pouze v paměti této obrazovky.</p></div>
          {registerMode && <label>Jméno nebo název profilu<input value={registerName} onChange={event => setRegisterName(event.target.value)} minLength={1} maxLength={120} required /></label>}
          <label>E-mail<input type="email" autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} required /></label>
          <label>Heslo<input type="password" autoComplete={registerMode ? "new-password" : "current-password"} value={password} onChange={event => setPassword(event.target.value)} minLength={registerMode ? 12 : 1} required /></label>
          <button className="business-os-primary" disabled={busy}>{busy ? "Probíhá..." : registerMode ? "Vytvořit účet a přihlásit" : "Přihlásit"}</button>
          <button className="business-os-link" type="button" onClick={() => setRegisterMode(value => !value)}>{registerMode ? "Mám již účet" : "Vytvořit nový účet"}</button>
        </form>
      ) : (
        <>
          <div className="business-os-orgbar">
            <label>Organizace<select value={organizationId} onChange={event => { setOrganizationId(event.target.value); setSelected(null); }}>
              {organizations.map(org => <option key={org.organization_id} value={org.organization_id}>{org.name}</option>)}
            </select></label>
            <form onSubmit={createOrganization}><label>Nová organizace<input value={newOrganization} onChange={event => setNewOrganization(event.target.value)} placeholder="Název firmy" maxLength={200} /></label><button disabled={busy || !newOrganization.trim()}>Vytvořit</button></form>
          </div>
          {!organizations.length ? <div className="business-os-empty">Zatím nemáte žádnou organizaci. Vytvořte první firemní pracovní prostředí.</div> : (
            <div className="business-os-layout">
              <nav className="business-os-nav" aria-label="Business OS oblasti">
                {resources.map(([key, label]) => <button key={key} className={resourceType === key ? "active" : ""} onClick={() => { setResourceType(key); setSelected(null); }}>{label}</button>)}
              </nav>
              <div className="business-os-content">
                {resourceType === "invoices" ? (
                  <BusinessFinancePanel token={token} organizationId={organizationId} />
                ) : ["projects", "tasks", "calendar_events"].includes(resourceType) ? (
                  <ProjectCalendarPanel
                    token={token}
                    organizationId={organizationId}
                    initialSection={resourceType === "tasks" ? "tasks" : resourceType === "calendar_events" ? "calendar" : "projects"}
                  />
                ) : ["customers", "contacts", "leads"].includes(resourceType) ? (
                  <BusinessCRMPanel
                    token={token}
                    organizationId={organizationId}
                    entityType={resourceType === "customers" ? "customer" : resourceType === "contacts" ? "contact" : "lead"}
                  />
                ) : resourceType === "acquisition" ? (
                  <CustomerAcquisitionPanel token={token} organizationId={organizationId} />
                ) : (
                  <>
                    <div className="business-os-toolbar"><div><p className="business-os-kicker">SPRÁVA DAT</p><h3>{resourceLabel}</h3><span>{records.length} záznamů · stránka max. 100</span></div>
                      <div><input aria-label="Hledat" value={query} onChange={event => setQuery(event.target.value)} placeholder="Hledat záznamy…" /><button type="button" onClick={() => void loadRecords()}>Hledat</button><button type="button" className="business-os-primary" onClick={beginCreate}>+ Nový záznam</button></div>
                    </div>
                    <div className="business-os-records">
                      {records.length === 0 ? <p className="business-os-empty">V této oblasti zatím nejsou žádné záznamy.</p> : records.map(record => (
                        <article key={record.resource_id} className={selected?.resource_id === record.resource_id ? "business-os-record selected" : "business-os-record"}>
                          <button type="button" className="business-os-record-main" onClick={() => beginEdit(record)}><strong>{record.name}</strong><span>{record.status} · verze {record.version}</span><small>{record.description || record.resource_id}</small></button>
                          <button type="button" onClick={() => void archiveRecord(record)} disabled={busy || record.status === "archived"}>Archivovat</button>
                        </article>
                      ))}
                    </div>
                    <form className="business-os-editor" onSubmit={saveRecord}>
                      <h3>{selected ? "Upravit záznam" : "Nový záznam"}</h3>
                      <label>Název<input value={name} onChange={event => setName(event.target.value)} maxLength={200} required /></label>
                      <label>Popis<textarea value={description} onChange={event => setDescription(event.target.value)} maxLength={5000} rows={2} /></label>
                      {selected && <label>Stav<input value={status} onChange={event => setStatus(event.target.value)} maxLength={40} /></label>}
                      <label>Strukturovaná metadata (JSON)<textarea className="business-os-json" value={dataJson} onChange={event => setDataJson(event.target.value)} rows={8} spellCheck={false} /></label>
                      <div className="business-os-editor-actions"><button type="submit" className="business-os-primary" disabled={busy || !name.trim()}>{busy ? "Ukládám…" : "Uložit záznam"}</button>{selected && <button type="button" onClick={beginCreate}>Zrušit úpravy</button>}</div>
                      <p className="business-os-footnote">Data se ukládají do existujícího tenant-scoped API. Metadata nejsou účetní knihou ani automatickým vykonáním workflow.</p>
                    </form>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
