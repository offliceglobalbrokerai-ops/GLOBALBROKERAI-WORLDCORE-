import { useCallback, useEffect, useState, type FormEvent } from "react";
import "./assistant-workspace.css";

type EventItem = {
  event_id: string; title: string; starts_at: string; ends_at: string;
  location: string | null; notes: string;
};
type TaskItem = {
  task_id: string; title: string; description: string; due_at: string | null;
  priority: "low" | "normal" | "high" | "urgent"; status: "open" | "done";
};
type Preferences = {
  locale: string; timezone: string; response_style: "concise" | "detailed";
  morning_briefing_enabled: boolean; morning_briefing_time: string;
};
type Organization = { organization_id: string; name: string; role?: string };
type Overview = { events: EventItem[]; tasks: TaskItem[]; preferences?: Preferences };

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const emptyPreferences: Preferences = {
  locale: navigator.language || "en",
  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  response_style: "concise",
  morning_briefing_enabled: true,
  morning_briefing_time: "07:00"
};

async function request<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiBase + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...init?.headers
    }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function localIso(value: string): string {
  return new Date(value).toISOString();
}

export default function AssistantWorkspace() {
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [mode, setMode] = useState<"personal" | "business">("personal");
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [overview, setOverview] = useState<Overview>({ events: [], tasks: [] });
  const [preferences, setPreferences] = useState<Preferences>(emptyPreferences);
  const [eventTitle, setEventTitle] = useState("");
  const [eventStart, setEventStart] = useState("");
  const [eventEnd, setEventEnd] = useState("");
  const [eventLocation, setEventLocation] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskPriority, setTaskPriority] = useState<TaskItem["priority"]>("normal");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const scope = mode === "personal"
    ? "/personal"
    : `/business?organization_id=${encodeURIComponent(organizationId)}`;
  const scopedPath = (resource: string) => mode === "personal"
    ? `/personal/${resource}`
    : `/business/${resource}?organization_id=${encodeURIComponent(organizationId)}`;

  const refresh = useCallback(async () => {
    if (!token || (mode === "business" && !organizationId)) return;
    setError("");
    try {
      const data = await request<Overview>(
        mode === "personal" ? "/personal/overview" : `/business/overview?organization_id=${encodeURIComponent(organizationId)}`,
        token
      );
      setOverview(data);
      if (data.preferences) setPreferences(data.preferences);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load workspace");
    }
  }, [token, mode, organizationId]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function authenticate(event: FormEvent<HTMLFormElement>, action: "login" | "register") {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      if (action === "register") {
        await request("/auth/register", "", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, display_name: displayName, password })
        });
      }
      const response = await fetch(apiBase + "/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Login failed");
      setToken(data.access_token as string);
      setNotice("Přihlášení proběhlo. Relace zůstává pouze v paměti této obrazovky.");
      const orgResponse = await fetch(apiBase + "/organizations", {
        headers: { Authorization: `Bearer ${data.access_token}` }
      });
      if (orgResponse.ok) {
        const orgData = await orgResponse.json();
        const items = (orgData.organizations ?? []) as Organization[];
        setOrganizations(items);
        if (items[0]) setOrganizationId(items[0].organization_id);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Authentication failed");
    } finally { setBusy(false); }
  }

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organizationName.trim()) return;
    setBusy(true); setError("");
    try {
      const created = await request<Organization>("/organizations", token, {
        method: "POST", body: JSON.stringify({ name: organizationName.trim() })
      });
      const refreshed = await request<{ organizations: Organization[] }>("/organizations", token);
      setOrganizations(refreshed.organizations);
      setOrganizationId(created.organization_id);
      setOrganizationName("");
      setNotice("Firemní pracovní prostor byl vytvořen.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Organization creation failed");
    } finally { setBusy(false); }
  }

  async function createEvent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!eventTitle.trim() || !eventStart || !eventEnd) return;
    setBusy(true); setError("");
    try {
      await request(scopedPath("events"), token, {
        method: "POST",
        body: JSON.stringify({
          title: eventTitle.trim(), starts_at: localIso(eventStart), ends_at: localIso(eventEnd),
          location: eventLocation.trim() || null
        })
      });
      setEventTitle(""); setEventStart(""); setEventEnd(""); setEventLocation("");
      setNotice("Událost byla uložena.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Event creation failed");
    } finally { setBusy(false); }
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!taskTitle.trim()) return;
    setBusy(true); setError("");
    try {
      await request(scopedPath("tasks"), token, {
        method: "POST",
        body: JSON.stringify({ title: taskTitle.trim(), priority: taskPriority })
      });
      setTaskTitle(""); setTaskPriority("normal");
      setNotice("Úkol byl uložen.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task creation failed");
    } finally { setBusy(false); }
  }

  async function updateTask(task: TaskItem, changes: Partial<TaskItem>) {
    if (mode !== "personal") return;
    setBusy(true); setError("");
    try {
      await request(`/personal/tasks/${encodeURIComponent(task.task_id)}`, token, {
        method: "PATCH", body: JSON.stringify(changes)
      });
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task update failed");
    } finally { setBusy(false); }
  }

  async function savePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await request("/personal/preferences", token, {
        method: "PUT", body: JSON.stringify(preferences)
      });
      setNotice("Nastavení bylo uloženo. Samotné automatické ranní spouštění bude doplněno v další etapě.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Settings update failed");
    } finally { setBusy(false); }
  }

  function logout() {
    setToken(""); setOverview({ events: [], tasks: [] }); setOrganizations([]);
    setOrganizationId(""); setNotice("Byli jste odhlášeni z této obrazovky.");
  }

  return (
    <section className="assistant-workspace" aria-labelledby="assistant-title">
      <div className="aw-heading">
        <div><p className="aw-kicker">PERSONAL X / BUSINESS X</p><h2 id="assistant-title">Osobní a pracovní asistent</h2>
          <p>Kalendář, úkoly a nastavení v jednom účtu WORLD CORE X.</p></div>
        <span className="aw-state">{token ? "ÚČET PŘIHLÁŠEN" : "ČEKÁ NA PŘIHLÁŠENÍ"}</span>
      </div>

      {error && <div className="aw-alert" role="alert">{error}</div>}
      {notice && <div className="aw-notice" role="status">{notice}</div>}

      {!token ? (
        <form className="aw-auth" onSubmit={(event) => void authenticate(event, "login")}>
          <div><h3>Přihlášení k asistentovi</h3><p>Relace se uchovává pouze v paměti aplikace a po obnovení stránky se znovu přihlásíte.</p></div>
          <label>E-mail<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required autoComplete="email" /></label>
          <label>Heslo<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required autoComplete="current-password" /></label>
          <button className="aw-primary" disabled={busy}>Přihlásit</button>
          <details><summary>Vytvořit nový účet</summary>
            <label>Jméno<input value={displayName} onChange={(event) => setDisplayName(event.target.value)} required minLength={1} /></label>
            <button type="button" className="aw-secondary" disabled={busy || !displayName.trim()} onClick={(event) => {
              const form = event.currentTarget.closest("form");
              if (form) void authenticate({ preventDefault: () => undefined } as FormEvent<HTMLFormElement>, "register");
            }}>Registrovat účet</button>
          </details>
        </form>
      ) : (
        <>
          <div className="aw-toolbar">
            <div className="aw-tabs" role="group" aria-label="Typ pracovního prostoru">
              <button className={mode === "personal" ? "selected" : ""} onClick={() => setMode("personal")}>PERSONAL</button>
              <button className={mode === "business" ? "selected" : ""} onClick={() => setMode("business")}>BUSINESS</button>
            </div>
            <button className="aw-secondary" onClick={() => void refresh()} disabled={busy}>Obnovit</button>
            <button className="aw-secondary" onClick={logout}>Odhlásit</button>
          </div>

          {mode === "business" && (
            <div className="aw-org">
              <label>Firemní prostor<select value={organizationId} onChange={(event) => setOrganizationId(event.target.value)}>
                <option value="">Vyberte organizaci</option>
                {organizations.map((org) => <option key={org.organization_id} value={org.organization_id}>{org.name}</option>)}
              </select></label>
              {!organizations.length && <form onSubmit={(event) => void createOrganization(event)}>
                <label>Název organizace<input value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} required /></label>
                <button className="aw-primary" disabled={busy}>Vytvořit firemní prostor</button>
              </form>}
            </div>
          )}

          {mode === "personal" && (
            <div className="aw-preferences">
              <form onSubmit={(event) => void savePreferences(event)}>
                <label>Jazyk<input value={preferences.locale} onChange={(event) => setPreferences({ ...preferences, locale: event.target.value })} /></label>
                <label>Časové pásmo<input value={preferences.timezone} onChange={(event) => setPreferences({ ...preferences, timezone: event.target.value })} /></label>
                <label>Styl odpovědí<select value={preferences.response_style} onChange={(event) => setPreferences({ ...preferences, response_style: event.target.value as Preferences["response_style"] })}><option value="concise">Stručný</option><option value="detailed">Podrobný</option></select></label>
                <label>Ranní přehled v<input type="time" value={preferences.morning_briefing_time} onChange={(event) => setPreferences({ ...preferences, morning_briefing_time: event.target.value })} /></label>
                <label className="aw-check"><input type="checkbox" checked={preferences.morning_briefing_enabled} onChange={(event) => setPreferences({ ...preferences, morning_briefing_enabled: event.target.checked })} /> Přeji si ranní přehled</label>
                <button className="aw-secondary" disabled={busy}>Uložit nastavení</button>
              </form>
              <small>Uložení času je připravené. Automatické spouštění a oznámení zatím nejsou naprogramované.</small>
            </div>
          )}

          <div className="aw-grid">
            <section className="aw-card">
              <div className="aw-card-title"><div><span>PLÁNOVÁNÍ</span><h3>Události</h3></div><b>{overview.events.length}</b></div>
              <form onSubmit={(event) => void createEvent(event)} className="aw-form">
                <label>Název<input value={eventTitle} onChange={(event) => setEventTitle(event.target.value)} required placeholder="Schůzka, lékař, jednání..." /></label>
                <div className="aw-two"><label>Začátek<input type="datetime-local" value={eventStart} onChange={(event) => setEventStart(event.target.value)} required /></label><label>Konec<input type="datetime-local" value={eventEnd} onChange={(event) => setEventEnd(event.target.value)} required /></label></div>
                <label>Místo<input value={eventLocation} onChange={(event) => setEventLocation(event.target.value)} placeholder="Adresa nebo místo" /></label>
                <button className="aw-primary" disabled={busy || (mode === "business" && !organizationId)}>Přidat událost</button>
              </form>
              <div className="aw-list">{overview.events.map((item) => <article key={item.event_id}>
                <time>{new Date(item.starts_at).toLocaleString()}</time><strong>{item.title}</strong>
                {item.location && <small>{item.location}</small>}
              </article>)}{!overview.events.length && <p className="aw-empty">Zatím žádné události.</p>}</div>
            </section>

            <section className="aw-card">
              <div className="aw-card-title"><div><span>ORGANIZACE</span><h3>Úkoly</h3></div><b>{overview.tasks.filter((item) => item.status === "open").length}</b></div>
              <form onSubmit={(event) => void createTask(event)} className="aw-form">
                <label>Nový úkol<input value={taskTitle} onChange={(event) => setTaskTitle(event.target.value)} required placeholder="Co je potřeba udělat?" /></label>
                <label>Priorita<select value={taskPriority} onChange={(event) => setTaskPriority(event.target.value as TaskItem["priority"])}><option value="low">Nízká</option><option value="normal">Normální</option><option value="high">Vysoká</option><option value="urgent">Urgentní</option></select></label>
                <button className="aw-primary" disabled={busy || (mode === "business" && !organizationId)}>Přidat úkol</button>
              </form>
              <div className="aw-list">{overview.tasks.map((item) => <article className={item.status === "done" ? "completed" : ""} key={item.task_id}>
                <div className="aw-task-line">{mode === "personal" && <input type="checkbox" checked={item.status === "done"} onChange={(event) => void updateTask(item, { status: event.target.checked ? "done" : "open" })} aria-label={`Splnit úkol ${item.title}`} />}
                  <strong>{item.title}</strong><span className={`aw-priority ${item.priority}`}>{item.priority}</span></div>
              </article>)}{!overview.tasks.length && <p className="aw-empty">Zatím žádné úkoly.</p>}</div>
              {mode === "business" && <small>Firemní úkoly jsou v této první etapě pouze osobní záznamy člena v dané organizaci; sdílené týmové úkoly budou doplněny po rozšíření oprávnění.</small>}
            </section>
          </div>
        </>
      )}
    </section>
  );
}
