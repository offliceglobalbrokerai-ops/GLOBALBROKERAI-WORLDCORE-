import { useCallback, useEffect, useState, type FormEvent } from "react";
import "./CustomerAcquisitionPanel.css";

type Campaign = {
  campaign_id: string; name: string; channel: string; status: string;
  objective: string; budget_minor: number | null; currency_code: string | null; version: number;
};
type Source = { source_id: string; source_type: string; name: string; is_active: number };
type Lead = {
  entity_id: string; display_name: string; email?: string | null; company_name?: string;
  lifecycle_status: string; source?: string;
};
type Followup = {
  followup_id: string; lead_entity_id: string; assigned_to: string;
  due_at: string; status: string; priority: number; task_text: string; version: number;
};
type Activity = {
  activity_id: string; activity_type: string; subject: string; body: string;
  occurred_at: string; created_by: string;
};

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
  return response.json() as Promise<T>;
}

export default function CustomerAcquisitionPanel({
  token, organizationId
}: { token: string; organizationId: string }) {
  const [tab, setTab] = useState<"overview" | "campaigns" | "leads" | "followups">("overview");
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [followups, setFollowups] = useState<Followup[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [selectedLead, setSelectedLead] = useState("");
  const [currentUserId, setCurrentUserId] = useState("");
  const [campaignName, setCampaignName] = useState("");
  const [campaignChannel, setCampaignChannel] = useState("website");
  const [sourceName, setSourceName] = useState("");
  const [sourceType, setSourceType] = useState("website");
  const [activitySubject, setActivitySubject] = useState("");
  const [activityBody, setActivityBody] = useState("");
  const [followupText, setFollowupText] = useState("");
  const [followupDue, setFollowupDue] = useState("");
  const [assignedTo, setAssignedTo] = useState("");
  const [attributionSource, setAttributionSource] = useState("");
  const [attributionCampaign, setAttributionCampaign] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const root = `/organizations/${encodeURIComponent(organizationId)}/acquisition`;

  const load = useCallback(async () => {
    if (!token || !organizationId) return;
    setError("");
    try {
      const [campaignResult, sourceResult, leadResult, followupResult, me] = await Promise.all([
        call<{ campaigns: Campaign[] }>(root + "/campaigns", token),
        call<{ sources: Source[] }>(root + "/sources", token),
        call<{ entities: Lead[] }>(`/organizations/${encodeURIComponent(organizationId)}/crm/entities?entity_type=lead&limit=100&offset=0`, token),
        call<{ followups: Followup[] }>(root + "/followups", token),
        call<{ user_id: string }>("/auth/me", token)
      ]);
      setCampaigns(campaignResult.campaigns);
      setSources(sourceResult.sources);
      setLeads(leadResult.entities);
      setFollowups(followupResult.followups);
      setCurrentUserId(me.user_id);
      setAssignedTo(me.user_id);
      setAttributionSource(value => value || sourceResult.sources[0]?.source_id || "");
      setSelectedLead(value => value && leadResult.entities.some(item => item.entity_id === value)
        ? value : leadResult.entities[0]?.entity_id ?? "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Načtení akvizičních dat selhalo");
    }
  }, [token, organizationId, root]);

  useEffect(() => { void load(); }, [load]);

  const loadActivities = useCallback(async () => {
    if (!selectedLead) { setActivities([]); return; }
    try {
      const result = await call<{ activities: Activity[] }>(
        root + `/leads/${encodeURIComponent(selectedLead)}/activities`, token
      );
      setActivities(result.activities);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Načtení aktivit selhalo");
    }
  }, [root, selectedLead, token]);

  useEffect(() => { void loadActivities(); }, [loadActivities]);

  async function submitCampaign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await call(root + "/campaigns", token, {
        method: "POST",
        body: JSON.stringify({ name: campaignName.trim(), channel: campaignChannel })
      });
      setCampaignName(""); setNotice("Kampaň byla uložena jako koncept."); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření kampaně selhalo"); }
    finally { setBusy(false); }
  }

  async function transitionCampaign(item: Campaign, status: "scheduled" | "active" | "paused" | "completed") {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(root + `/campaigns/${encodeURIComponent(item.campaign_id)}/transition`, token, {
        method: "POST",
        body: JSON.stringify({ expected_version: item.version, status })
      });
      setNotice("Stav kampaně byl změněn."); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Změna kampaně selhala"); }
    finally { setBusy(false); }
  }

  async function submitAttribution(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selectedLead || !attributionSource) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(root + `/leads/${encodeURIComponent(selectedLead)}/attributions`, token, {
        method: "POST",
        body: JSON.stringify({
          source_id: attributionSource,
          campaign_id: attributionCampaign || null,
          attribution_model: "manual"
        })
      });
      setNotice("Zdroj obchodní příležitosti byl zaznamenán.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Přiřazení zdroje selhalo"); }
    finally { setBusy(false); }
  }

  async function submitSource(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await call(root + "/sources", token, {
        method: "POST", body: JSON.stringify({ name: sourceName.trim(), source_type: sourceType })
      });
      setSourceName(""); setNotice("Zdroj byl vytvořen."); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření zdroje selhalo"); }
    finally { setBusy(false); }
  }

  async function submitActivity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selectedLead) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(root + `/leads/${encodeURIComponent(selectedLead)}/activities`, token, {
        method: "POST",
        body: JSON.stringify({ activity_type: "note", subject: activitySubject.trim(), body: activityBody })
      });
      setActivitySubject(""); setActivityBody(""); setNotice("Aktivita byla přidána.");
      await loadActivities();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Uložení aktivity selhalo"); }
    finally { setBusy(false); }
  }

  async function submitFollowup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selectedLead) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(root + `/leads/${encodeURIComponent(selectedLead)}/followups`, token, {
        method: "POST",
        body: JSON.stringify({
          assigned_to: assignedTo || currentUserId,
          due_at: new Date(followupDue).toISOString(),
          task_text: followupText.trim(),
          priority: 2
        })
      });
      setFollowupText(""); setFollowupDue(""); setNotice("Následný úkol byl vytvořen."); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření úkolu selhalo"); }
    finally { setBusy(false); }
  }

  async function completeFollowup(item: Followup) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(root + `/followups/${encodeURIComponent(item.followup_id)}`, token, {
        method: "PATCH",
        body: JSON.stringify({ expected_version: item.version, status: "done" })
      });
      setNotice("Úkol byl označen jako dokončený."); await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Aktualizace úkolu selhala"); }
    finally { setBusy(false); }
  }

  const activeCampaigns = campaigns.filter(item => item.status === "active").length;
  const openFollowups = followups.filter(item => item.status === "open" || item.status === "snoozed").length;

  return (
    <section className="acq-panel" aria-label="Customer Acquisition X">
      <div className="acq-heading">
        <div><p className="acq-kicker">WORLD CORE X · BUSINESS GROWTH</p>
          <h2>CUSTOMER ACQUISITION X</h2>
          <p>Správa obchodních příležitostí, kampaní a následných kroků.</p></div>
        <button type="button" onClick={() => void load()} disabled={busy}>Obnovit data</button>
      </div>
      {error && <div className="acq-alert" role="alert">{error}</div>}
      {notice && <div className="acq-notice" role="status">{notice}</div>}
      <nav className="acq-tabs" aria-label="Akviziční moduly">
        {([
          ["overview", "Přehled"], ["campaigns", "Kampaně"],
          ["leads", "Leady"], ["followups", "Následné úkoly"]
        ] as const).map(([key, label]) =>
          <button type="button" key={key} className={tab === key ? "active" : ""}
            onClick={() => setTab(key)}>{label}</button>
        )}
      </nav>

      {tab === "overview" && <>
        <div className="acq-metrics">
          <article><span>Potenciální zákazníci</span><strong>{leads.length}</strong></article>
          <article><span>Kampaně</span><strong>{campaigns.length}</strong></article>
          <article><span>Aktivní kampaně</span><strong>{activeCampaigns}</strong></article>
          <article><span>Otevřené následné úkoly</span><strong>{openFollowups}</strong></article>
        </div>
        <div className="acq-columns">
          <section className="acq-card"><h3>Poslední kampaně</h3>
            {campaigns.length ? campaigns.slice(0, 5).map(item =>
              <div className="acq-list-row" key={item.campaign_id}><strong>{item.name}</strong><span>{item.channel} · {item.status}</span></div>
            ) : <p className="acq-empty">Zatím nejsou vytvořeny kampaně.</p>}
          </section>
          <section className="acq-card"><h3>Další obchodní krok</h3>
            <p>Vyberte lead, zaznamenejte komunikaci a naplánujte následný úkol. Stav kampaně zůstává pod kontrolou oprávněného správce.</p>
            <button type="button" onClick={() => setTab("leads")}>Otevřít leady</button>
          </section>
        </div>
      </>}

      {tab === "campaigns" && <div className="acq-columns">
        <section className="acq-card"><h3>Vytvořit kampaň</h3>
          <form onSubmit={submitCampaign}>
            <label>Název kampaně<input value={campaignName} onChange={event => setCampaignName(event.target.value)} maxLength={160} required /></label>
            <label>Kanál<select value={campaignChannel} onChange={event => setCampaignChannel(event.target.value)}>
              <option value="website">Web</option><option value="email">E-mail</option>
              <option value="partner">Partner</option><option value="advertising">Reklama</option>
              <option value="event">Událost</option><option value="referral">Doporučení</option>
            </select></label>
            <button type="submit" disabled={busy || !campaignName.trim()}>Uložit koncept</button>
          </form>
        </section>
        <section className="acq-card"><h3>Evidence kampaní</h3>
          {campaigns.length ? campaigns.map(item =>
            <div className="acq-list-row" key={item.campaign_id}>
              <div><strong>{item.name}</strong><span>{item.channel} · {item.status} · v{item.version}</span></div>
              <div>
                {item.status === "draft" && <button type="button" disabled={busy} onClick={() => void transitionCampaign(item, "scheduled")}>Naplánovat</button>}
                {item.status === "scheduled" && <button type="button" disabled={busy} onClick={() => void transitionCampaign(item, "active")}>Aktivovat</button>}
                {item.status === "active" && <button type="button" disabled={busy} onClick={() => void transitionCampaign(item, "paused")}>Pozastavit</button>}
                {item.status === "paused" && <button type="button" disabled={busy} onClick={() => void transitionCampaign(item, "active")}>Obnovit</button>}
              </div>
            </div>
          ) : <p className="acq-empty">Žádné kampaně.</p>}
        </section>
        <section className="acq-card"><h3>Obchodní zdroje</h3>
          <form onSubmit={submitSource}>
            <label>Název zdroje<input value={sourceName} onChange={event => setSourceName(event.target.value)} maxLength={160} required /></label>
            <label>Typ zdroje<select value={sourceType} onChange={event => setSourceType(event.target.value)}>
              <option value="website">Web</option><option value="referral">Doporučení</option>
              <option value="partner">Partner</option><option value="manual">Ruční</option>
              <option value="advertising">Reklama</option><option value="event">Událost</option>
              <option value="import">Import</option>
            </select></label>
            <button type="submit" disabled={busy || !sourceName.trim()}>Přidat zdroj</button>
          </form>
          <p className="acq-hint">Správa zdrojů vyžaduje roli administrátora.</p>
          {sources.map(item => <div className="acq-list-row" key={item.source_id}><strong>{item.name}</strong><span>{item.source_type}</span></div>)}
        </section>
      </div>}

      {tab === "leads" && <div className="acq-columns">
        <section className="acq-card"><h3>Lead inbox</h3>
          {leads.length ? leads.map(item =>
            <button type="button" key={item.entity_id}
              className={selectedLead === item.entity_id ? "acq-lead selected" : "acq-lead"}
              onClick={() => setSelectedLead(item.entity_id)}>
              <strong>{item.display_name}</strong><span>{item.company_name || item.email || "Bez kontaktních údajů"}</span>
              <small>{item.lifecycle_status}</small>
            </button>
          ) : <p className="acq-empty">Žádné leady. Nové leady založte v CRM.</p>}
        </section>
        <section className="acq-card"><h3>Aktivity a další krok</h3>
          {selectedLead ? <>
            <form onSubmit={submitAttribution}>
              <h4>Přiřadit obchodní zdroj</h4>
              <label>Zdroj<select value={attributionSource} onChange={event => setAttributionSource(event.target.value)} required>
                <option value="">Vyberte zdroj</option>
                {sources.map(item => <option key={item.source_id} value={item.source_id}>{item.name}</option>)}
              </select></label>
              <label>Kampaň<select value={attributionCampaign} onChange={event => setAttributionCampaign(event.target.value)}>
                <option value="">Bez kampaně</option>
                {campaigns.map(item => <option key={item.campaign_id} value={item.campaign_id}>{item.name}</option>)}
              </select></label>
              <button type="submit" disabled={busy || !attributionSource}>Uložit zdroj</button>
            </form>
            <form onSubmit={submitActivity}>
              <label>Předmět aktivity<input value={activitySubject} onChange={event => setActivitySubject(event.target.value)} maxLength={200} required /></label>
              <label>Poznámka<textarea value={activityBody} onChange={event => setActivityBody(event.target.value)} rows={3} maxLength={10000} /></label>
              <button type="submit" disabled={busy}>Zaznamenat aktivitu</button>
            </form>
            <form onSubmit={submitFollowup}>
              <h4>Naplánovat následný úkol</h4>
              <label>Úkol<input value={followupText} onChange={event => setFollowupText(event.target.value)} maxLength={1000} required /></label>
              <label>Termín<input type="datetime-local" value={followupDue} onChange={event => setFollowupDue(event.target.value)} required /></label>
              <label>Přiřadit uživateli ID<input value={assignedTo} onChange={event => setAssignedTo(event.target.value)} required /></label>
              <button type="submit" disabled={busy || !followupDue}>Vytvořit úkol</button>
            </form>
            <h4>Historie aktivit</h4>
            {activities.map(item => <div className="acq-activity" key={item.activity_id}><strong>{item.subject}</strong><span>{item.activity_type} · {new Date(item.occurred_at).toLocaleString()}</span><p>{item.body}</p></div>)}
          </> : <p className="acq-empty">Vyberte lead z levého seznamu.</p>}
        </section>
      </div>}

      {tab === "followups" && <section className="acq-card">
        <h3>Fronta následných úkolů</h3>
        {followups.length ? followups.map(item =>
          <div className="acq-list-row" key={item.followup_id}>
            <div><strong>{item.task_text}</strong><span>Lead {item.lead_entity_id.slice(0, 8)} · {new Date(item.due_at).toLocaleString()} · {item.assigned_to}</span></div>
            <div><span>{item.status}</span>
              {item.status !== "done" && item.status !== "cancelled" &&
                <button type="button" disabled={busy} onClick={() => void completeFollowup(item)}>Dokončit</button>}
            </div>
          </div>
        ) : <p className="acq-empty">Žádné následné úkoly.</p>}
      </section>}
      <p className="acq-footnote">Údaje pocházejí z přihlášené organizace. Odesílání marketingových zpráv a publikování kampaní není v této první verzi povoleno.</p>
    </section>
  );
}
