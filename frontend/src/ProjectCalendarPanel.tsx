import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

type Project = { project_id: string; name: string; description: string; status: string; start_date: string | null; due_date: string | null; version: number };
type Task = { task_id: string; project_id: string; title: string; description: string; status: "open" | "in_progress" | "blocked" | "completed" | "cancelled"; assignee_ref: string | null; due_date: string | null; version: number };
type CalendarEvent = { event_id: string; project_id: string | null; title: string; description: string; starts_at: string; ends_at: string; location: string; status: "scheduled" | "cancelled"; version: number };
type Dependency = { dependency_id: string; depends_on_task_id: string; prerequisite_title: string; prerequisite_status: string };
type Section = "projects" | "tasks" | "calendar";

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
async function projectCall<T>(path: string, token: string, init?: RequestInit): Promise<T> {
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
function localIso(value: string): string {
  const parsed = new Date(value);
  if (!value || Number.isNaN(parsed.getTime())) throw new Error("Zadejte platné datum a čas.");
  return parsed.toISOString();
}
function displayDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "Bez termínu";
}

export default function ProjectCalendarPanel({ token, organizationId, initialSection = "projects" }: {
  token: string; organizationId: string; initialSection?: Section;
}) {
  const [section, setSection] = useState<Section>(initialSection);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [dependencies, setDependencies] = useState<Record<string, Dependency[]>>({});
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [projectStart, setProjectStart] = useState("");
  const [projectDue, setProjectDue] = useState("");
  const [taskTitle, setTaskTitle] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [taskDue, setTaskDue] = useState("");
  const [taskAssignee, setTaskAssignee] = useState("");
  const [eventTitle, setEventTitle] = useState("");
  const [eventStart, setEventStart] = useState("");
  const [eventEnd, setEventEnd] = useState("");
  const [eventLocation, setEventLocation] = useState("");
  const [eventDescription, setEventDescription] = useState("");
  const [eventProject, setEventProject] = useState("");
  const [dependencyChoice, setDependencyChoice] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const root = `/organizations/${encodeURIComponent(organizationId)}`;

  const selectedProject = useMemo(() => projects.find(project => project.project_id === projectId) ?? null, [projects, projectId]);

  useEffect(() => { setSection(initialSection); }, [initialSection]);

  const loadProjects = useCallback(async () => {
    const result = await projectCall<{ projects: Project[] }>(root + "/projects?limit=100", token);
    setProjects(result.projects);
    setProjectId(current => current && result.projects.some(project => project.project_id === current)
      ? current : result.projects[0]?.project_id ?? "");
  }, [root, token]);

  const loadTasks = useCallback(async () => {
    if (!projectId) { setTasks([]); setDependencies({}); return; }
    const result = await projectCall<{ tasks: Task[] }>(
      root + `/projects/${encodeURIComponent(projectId)}/tasks?limit=200`, token
    );
    setTasks(result.tasks);
    const pairs = await Promise.all(result.tasks.map(async task => {
      const deps = await projectCall<{ dependencies: Dependency[] }>(
        root + `/tasks/${encodeURIComponent(task.task_id)}/dependencies`, token
      );
      return [task.task_id, deps.dependencies] as const;
    }));
    setDependencies(Object.fromEntries(pairs));
  }, [root, token, projectId]);

  const loadEvents = useCallback(async () => {
    const now = new Date();
    const from = new Date(now.getTime() - 30 * 86400000);
    const to = new Date(now.getTime() + 120 * 86400000);
    const params = new URLSearchParams({ from_at: from.toISOString(), to_at: to.toISOString(), limit: "200" });
    const result = await projectCall<{ events: CalendarEvent[] }>(root + "/calendar/events?" + params, token);
    setEvents(result.events);
  }, [root, token]);

  useEffect(() => {
    let active = true;
    setError(""); setNotice("");
    void loadProjects().catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení projektů selhalo"); });
    void loadEvents().catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení kalendáře selhalo"); });
    return () => { active = false; };
  }, [loadProjects, loadEvents]);

  useEffect(() => {
    let active = true;
    void loadTasks().catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení úkolů selhalo"); });
    return () => { active = false; };
  }, [loadTasks]);

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const created = await projectCall<Project>(root + "/projects", token, {
        method: "POST",
        body: JSON.stringify({
          name: projectName.trim(), description: projectDescription.trim(),
          start_date: projectStart || null, due_date: projectDue || null
        })
      });
      setProjectName(""); setProjectDescription(""); setProjectStart(""); setProjectDue("");
      await loadProjects(); setProjectId(created.project_id); setNotice("Projekt vytvořen.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření projektu selhalo"); }
    finally { setBusy(false); }
  }

  async function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!projectId) return; setBusy(true); setError(""); setNotice("");
    try {
      await projectCall<Task>(root + `/projects/${encodeURIComponent(projectId)}/tasks`, token, {
        method: "POST",
        body: JSON.stringify({
          title: taskTitle.trim(), description: taskDescription.trim(),
          due_date: taskDue || null, assignee_ref: taskAssignee.trim() || null
        })
      });
      setTaskTitle(""); setTaskDescription(""); setTaskDue(""); setTaskAssignee("");
      await loadTasks(); setNotice("Úkol vytvořen.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření úkolu selhalo"); }
    finally { setBusy(false); }
  }

  async function updateTask(task: Task, status: Task["status"]) {
    setBusy(true); setError(""); setNotice("");
    try {
      await projectCall<Task>(root + `/tasks/${encodeURIComponent(task.task_id)}`, token, {
        method: "PATCH", body: JSON.stringify({ expected_version: task.version, status })
      });
      await loadTasks(); setNotice("Stav úkolu aktualizován.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Změna úkolu selhala"); }
    finally { setBusy(false); }
  }

  async function addDependency(task: Task) {
    const prerequisite = dependencyChoice[task.task_id];
    if (!prerequisite) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await projectCall(root + `/tasks/${encodeURIComponent(task.task_id)}/dependencies`, token, {
        method: "POST", body: JSON.stringify({ depends_on_task_id: prerequisite })
      });
      setDependencyChoice(current => ({ ...current, [task.task_id]: "" }));
      await loadTasks(); setNotice("Závislost úkolu přidána.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Přidání závislosti selhalo"); }
    finally { setBusy(false); }
  }

  async function removeDependency(task: Task, dependency: Dependency) {
    setBusy(true); setError(""); setNotice("");
    try {
      await projectCall(
        root + `/tasks/${encodeURIComponent(task.task_id)}/dependencies/${encodeURIComponent(dependency.depends_on_task_id)}`,
        token, { method: "DELETE" }
      );
      await loadTasks(); setNotice("Závislost odstraněna.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Odstranění závislosti selhalo"); }
    finally { setBusy(false); }
  }

  async function createEvent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await projectCall<CalendarEvent>(root + "/calendar/events", token, {
        method: "POST",
        body: JSON.stringify({
          title: eventTitle.trim(), starts_at: localIso(eventStart), ends_at: localIso(eventEnd),
          description: eventDescription.trim(), location: eventLocation.trim(),
          project_id: eventProject || null
        })
      });
      setEventTitle(""); setEventStart(""); setEventEnd(""); setEventLocation(""); setEventDescription(""); setEventProject("");
      await loadEvents(); setNotice("Událost přidána do kalendáře.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření události selhalo"); }
    finally { setBusy(false); }
  }

  async function cancelEvent(item: CalendarEvent) {
    setBusy(true); setError(""); setNotice("");
    try {
      await projectCall(root + `/calendar/events/${encodeURIComponent(item.event_id)}`, token, {
        method: "PATCH", body: JSON.stringify({ expected_version: item.version, status: "cancelled" })
      });
      await loadEvents(); setNotice("Událost zrušena.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Zrušení události selhalo"); }
    finally { setBusy(false); }
  }

  return (
    <div className="project-calendar">
      <div className="project-calendar-heading">
        <div><p className="business-os-kicker">PROJECT CONTROL · SCHEDULING</p><h3>Projekty, úkoly a kalendář</h3><p>Řízení práce s návaznostmi, termíny a auditovatelnými změnami.</p></div>
        <div className="project-calendar-tabs" role="tablist" aria-label="Projektové oblasti">
          {([["projects", "Projekty"], ["tasks", "Úkoly"], ["calendar", "Kalendář"]] as const).map(([key, label]) =>
            <button type="button" role="tab" aria-selected={section === key} className={section === key ? "active" : ""} key={key} onClick={() => setSection(key)}>{label}</button>
          )}
        </div>
      </div>
      {error && <div className="business-os-alert" role="alert">{error}</div>}
      {notice && <div className="business-os-notice" role="status">{notice}</div>}
      {section !== "calendar" && <div className="project-calendar-selector">
        <label>Aktivní projekt<select value={projectId} onChange={event => setProjectId(event.target.value)}>
          <option value="">Vyberte projekt</option>
          {projects.map(project => <option key={project.project_id} value={project.project_id}>{project.name} · {project.status}</option>)}
        </select></label>
        {selectedProject && <span>Termín: {displayDate(selectedProject.due_date)} · {tasks.length} úkolů</span>}
      </div>}
      {section === "projects" && <>
        <div className="project-calendar-list">
          {projects.map(project => <button type="button" key={project.project_id} className={project.project_id === projectId ? "selected" : ""} onClick={() => setProjectId(project.project_id)}>
            <strong>{project.name}</strong><span>{project.status} · {project.due_date || "Bez termínu"}</span><small>{project.description || "Bez popisu"}</small>
          </button>)}
          {!projects.length && <p className="business-os-empty">Zatím nejsou vytvořené žádné projekty.</p>}
        </div>
        <form className="project-calendar-form" onSubmit={createProject}>
          <h4>Nový projekt</h4>
          <label>Název<input value={projectName} onChange={event => setProjectName(event.target.value)} maxLength={200} required /></label>
          <label>Popis<textarea value={projectDescription} onChange={event => setProjectDescription(event.target.value)} maxLength={5000} rows={2} /></label>
          <div className="project-calendar-form-grid"><label>Začátek<input type="date" value={projectStart} onChange={event => setProjectStart(event.target.value)} /></label><label>Termín<input type="date" value={projectDue} onChange={event => setProjectDue(event.target.value)} /></label></div>
          <button className="business-os-primary" disabled={busy || !projectName.trim()}>Vytvořit projekt</button>
        </form>
      </>}
      {section === "tasks" && <>
        {!projectId ? <p className="business-os-empty">Nejdříve vytvořte nebo vyberte projekt.</p> : <>
          <div className="project-calendar-list">
            {tasks.map(task => <article className="project-calendar-task" key={task.task_id}>
              <div><strong>{task.title}</strong><span>{task.status} · {task.due_date || "Bez termínu"} · verze {task.version}</span><small>{task.description || "Bez popisu"}{task.assignee_ref ? ` · ${task.assignee_ref}` : ""}</small></div>
              <label>Stav<select value={task.status} disabled={busy} onChange={event => void updateTask(task, event.target.value as Task["status"])}>
                {(["open", "in_progress", "blocked", "completed", "cancelled"] as const).map(status => <option key={status} value={status}>{status}</option>)}
              </select></label>
              <div className="project-calendar-dependencies">
                <strong>Závislosti</strong>
                {(dependencies[task.task_id] ?? []).map(dep => <div key={dep.dependency_id}><span>{dep.prerequisite_title} · {dep.prerequisite_status}</span><button type="button" disabled={busy} onClick={() => void removeDependency(task, dep)}>Odebrat</button></div>)}
                <div><select aria-label={`Předpoklad pro ${task.title}`} value={dependencyChoice[task.task_id] ?? ""} onChange={event => setDependencyChoice(current => ({ ...current, [task.task_id]: event.target.value }))}>
                  <option value="">Přidat předpoklad…</option>
                  {tasks.filter(other => other.task_id !== task.task_id && !(dependencies[task.task_id] ?? []).some(dep => dep.depends_on_task_id === other.task_id)).map(other => <option key={other.task_id} value={other.task_id}>{other.title}</option>)}
                </select><button type="button" disabled={busy || !dependencyChoice[task.task_id]} onClick={() => void addDependency(task)}>Přidat</button></div>
              </div>
            </article>)}
            {!tasks.length && <p className="business-os-empty">Projekt zatím nemá žádné úkoly.</p>}
          </div>
          <form className="project-calendar-form" onSubmit={createTask}>
            <h4>Nový úkol</h4>
            <label>Název<input value={taskTitle} onChange={event => setTaskTitle(event.target.value)} maxLength={200} required /></label>
            <label>Popis<textarea value={taskDescription} onChange={event => setTaskDescription(event.target.value)} maxLength={5000} rows={2} /></label>
            <div className="project-calendar-form-grid"><label>Termín<input type="date" value={taskDue} onChange={event => setTaskDue(event.target.value)} /></label><label>Odpovědná osoba – ID<input value={taskAssignee} onChange={event => setTaskAssignee(event.target.value)} maxLength={200} /></label></div>
            <button className="business-os-primary" disabled={busy || !taskTitle.trim()}>Vytvořit úkol</button>
          </form>
        </>}
      </>}
      {section === "calendar" && <>
        <div className="project-calendar-list">
          {events.map(item => <article className="project-calendar-task" key={item.event_id}>
            <div><strong>{item.title}</strong><span>{displayDate(item.starts_at)} – {displayDate(item.ends_at)}</span><small>{item.location || "Bez místa"} · {item.status}</small></div>
            {item.status === "scheduled" && <button type="button" disabled={busy} onClick={() => void cancelEvent(item)}>Zrušit</button>}
          </article>)}
          {!events.length && <p className="business-os-empty">V tomto časovém okně nejsou žádné události.</p>}
        </div>
        <form className="project-calendar-form" onSubmit={createEvent}>
          <h4>Nová událost</h4>
          <label>Název<input value={eventTitle} onChange={event => setEventTitle(event.target.value)} maxLength={200} required /></label>
          <div className="project-calendar-form-grid"><label>Začátek<input type="datetime-local" value={eventStart} onChange={event => setEventStart(event.target.value)} required /></label><label>Konec<input type="datetime-local" value={eventEnd} onChange={event => setEventEnd(event.target.value)} required /></label></div>
          <label>Projekt<select value={eventProject} onChange={event => setEventProject(event.target.value)}><option value="">Bez propojení</option>{projects.map(project => <option key={project.project_id} value={project.project_id}>{project.name}</option>)}</select></label>
          <label>Místo<input value={eventLocation} onChange={event => setEventLocation(event.target.value)} maxLength={300} /></label>
          <label>Popis<textarea value={eventDescription} onChange={event => setEventDescription(event.target.value)} maxLength={5000} rows={2} /></label>
          <button className="business-os-primary" disabled={busy || !eventTitle.trim() || !eventStart || !eventEnd}>Přidat událost</button>
          <p className="business-os-footnote">Čas se převádí na UTC včetně časové zóny pro bezpečné uložení.</p>
        </form>
      </>}
    </div>
  );
}
