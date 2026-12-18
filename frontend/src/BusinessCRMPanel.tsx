import { useCallback, useEffect, useState, type FormEvent } from "react";

type CRMType = "customer" | "contact" | "lead";
type CRMEntity = {
  entity_id: string;
  tenant_id: string;
  entity_type: CRMType;
  display_name: string;
  email: string | null;
  company_name: string;
  phone: string;
  lifecycle_status: string;
  source: string;
  consents?: Array<{ purpose: string; state: string; evidence_reference: string | null }>;
};

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
async function crmCall<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiBase + path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...init?.headers }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string | { message?: string; duplicate_entity_id?: string } } | null;
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.message ?? `Požadavek selhal (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export default function BusinessCRMPanel({
  token, organizationId, entityType
}: { token: string; organizationId: string; entityType: CRMType }) {
  const [entities, setEntities] = useState<CRMEntity[]>([]);
  const [selected, setSelected] = useState<CRMEntity | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [phone, setPhone] = useState("");
  const [source, setSource] = useState("");
  const [query, setQuery] = useState("");
  const [purpose, setPurpose] = useState("marketing");
  const [consentState, setConsentState] = useState("unknown");
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const root = `/organizations/${encodeURIComponent(organizationId)}/crm`;

  const load = useCallback(async (search = query) => {
    const params = new URLSearchParams({ entity_type: entityType, limit: "100" });
    if (search.trim()) params.set("q", search.trim());
    const result = await crmCall<{ entities: CRMEntity[] }>(root + "/entities?" + params.toString(), token);
    setEntities(result.entities);
  }, [root, token, entityType, query]);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ entity_type: entityType, limit: "100" });
    void crmCall<{ entities: CRMEntity[] }>(root + "/entities?" + params.toString(), token)
      .then(result => { if (active) setEntities(result.entities); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení CRM selhalo"); });
    return () => { active = false; };
  }, [root, token, entityType]);

  async function createEntity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const created = await crmCall<CRMEntity>(root + "/entities", token, {
        method: "POST",
        body: JSON.stringify({
          entity_type: entityType, display_name: name.trim(), email: email.trim() || null,
          company_name: company.trim(), phone: phone.trim(), source: source.trim()
        })
      });
      setName(""); setEmail(""); setCompany(""); setPhone(""); setSource("");
      setSelected(created);
      setNotice("CRM záznam byl vytvořen.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření CRM záznamu selhalo"); }
    finally { setBusy(false); }
  }

  async function selectEntity(entity: CRMEntity) {
    setError(""); setNotice("");
    try {
      const detail = await crmCall<CRMEntity>(root + `/entities/${encodeURIComponent(entity.entity_id)}`, token);
      setSelected(detail);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Detail se nepodařilo načíst"); }
  }

  async function qualifyLead(entity: CRMEntity) {
    setBusy(true); setError(""); setNotice("");
    try {
      await crmCall<CRMEntity>(root + `/leads/${encodeURIComponent(entity.entity_id)}/qualify`, token, { method: "POST" });
      setNotice("Potenciální zákazník byl označen jako kvalifikovaný.");
      await load();
      await selectEntity(entity);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Kvalifikace selhala"); }
    finally { setBusy(false); }
  }

  async function saveConsent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await crmCall(root + `/entities/${encodeURIComponent(selected.entity_id)}/consent`, token, {
        method: "PUT",
        body: JSON.stringify({ purpose, state: consentState, evidence_reference: evidence.trim() || null })
      });
      setNotice("Záznam souhlasu byl aktualizován.");
      setEvidence("");
      await selectEntity(selected);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Uložení souhlasu selhalo"); }
    finally { setBusy(false); }
  }

  const title = entityType === "customer" ? "Zákazníci" : entityType === "contact" ? "Kontakty" : "Potenciální zákazníci";
  return (
    <section className="business-crm" aria-label={`CRM: ${title}`}>
      <header className="business-crm-heading">
        <div><p className="business-os-kicker">WORLD BUSINESS OS · CRM CORE</p><h3>{title}</h3>
          <p>Evidence kontaktů, zákazníků, kvalifikace a doložených souhlasů v rámci organizace.</p></div>
        <button type="button" onClick={() => void load()} disabled={busy}>Obnovit</button>
      </header>
      {error && <div className="business-os-alert" role="alert">{error}</div>}
      {notice && <div className="business-os-notice" role="status">{notice}</div>}
      <div className="business-crm-grid">
        <div className="business-crm-list">
          <div className="business-crm-search"><input aria-label="Hledat CRM záznamy" value={query} onChange={e => setQuery(e.target.value)} placeholder="Jméno, e-mail nebo firma" />
            <button type="button" onClick={() => void load(query)}>Hledat</button></div>
          {entities.length === 0 ? <p className="business-os-empty">Žádné záznamy.</p> : entities.map(entity => (
            <button type="button" key={entity.entity_id} className={selected?.entity_id === entity.entity_id ? "business-crm-item selected" : "business-crm-item"} onClick={() => void selectEntity(entity)}>
              <strong>{entity.display_name}</strong><span>{entity.email || "Bez e-mailu"} · {entity.lifecycle_status}</span><small>{entity.company_name || entity.entity_type}</small>
            </button>
          ))}
        </div>
        <div className="business-crm-workspace">
          <form className="business-crm-form" onSubmit={createEntity}>
            <h4>Nový záznam</h4>
            <label>Jméno / název<input value={name} onChange={e => setName(e.target.value)} maxLength={200} required /></label>
            <label>E-mail<input type="email" value={email} onChange={e => setEmail(e.target.value)} maxLength={254} /></label>
            <label>Společnost<input value={company} onChange={e => setCompany(e.target.value)} maxLength={200} /></label>
            <label>Telefon<input value={phone} onChange={e => setPhone(e.target.value)} maxLength={40} /></label>
            <label>Zdroj získání<input value={source} onChange={e => setSource(e.target.value)} maxLength={120} /></label>
            <button className="business-os-primary" type="submit" disabled={busy || !name.trim()}>{busy ? "Ukládám…" : "Vytvořit záznam"}</button>
          </form>
          {selected && <div className="business-crm-detail">
            <h4>{selected.display_name}</h4>
            <p>{selected.email || "Bez e-mailu"} · {selected.company_name || "Bez společnosti"}</p>
            <p>Typ: {selected.entity_type} · Stav: {selected.lifecycle_status}</p>
            {selected.entity_type === "lead" && selected.lifecycle_status === "new" &&
              <button type="button" onClick={() => void qualifyLead(selected)} disabled={busy}>Kvalifikovat lead</button>}
            <form className="business-crm-consent" onSubmit={saveConsent}>
              <h5>Evidence souhlasu a preferencí</h5>
              <label>Účel<select value={purpose} onChange={e => setPurpose(e.target.value)}><option value="marketing">Marketing</option><option value="service_updates">Provozní aktualizace</option></select></label>
              <label>Stav<select value={consentState} onChange={e => setConsentState(e.target.value)}><option value="unknown">Neznámý</option><option value="granted">Udělen</option><option value="denied">Odmítnut</option><option value="withdrawn">Odvolán</option></select></label>
              <label>Reference důkazu<input value={evidence} onChange={e => setEvidence(e.target.value)} maxLength={1000} placeholder="Povinná pro udělen / odmítnut / odvolán" /></label>
              <button type="submit" disabled={busy}>Uložit souhlas</button>
              <p className="business-os-footnote">Evidence se ukládá jako reference; systém zatím neověřuje její pravost ani právní titul.</p>
            </form>
            <div className="business-crm-consent-status"><strong>Aktuální záznamy</strong>
              {(selected.consents ?? []).length === 0 ? <p>Dosud bez záznamu souhlasu.</p> : selected.consents?.map(item => <p key={item.purpose}>{item.purpose}: {item.state}</p>)}
            </div>
          </div>}
        </div>
      </div>
    </section>
  );
}
