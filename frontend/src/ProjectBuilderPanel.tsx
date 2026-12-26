import { useEffect, useState, type FormEvent } from "react";
import { api, type IDEProject } from "./api";

export default function ProjectBuilderPanel() {
  const [projects, setProjects] = useState<IDEProject[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("TypeScript");
  const [framework, setFramework] = useState("React");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const selected = projects.find((project) => project.project_id === selectedId) ?? null;

  async function refresh() {
    setError("");
    try {
      const result = await api.projects();
      setProjects(result.projects);
      setSelectedId((current) => current && result.projects.some((item) => item.project_id === current)
        ? current
        : result.projects[0]?.project_id ?? "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Project registry unavailable");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function createProject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim() || !language.trim()) return;
    setSaving(true);
    setError("");
    try {
      const created = await api.createProject({
        name: name.trim(),
        description: description.trim(),
        language: language.trim(),
        framework: framework.trim()
      });
      setProjects((current) => [created, ...current.filter((item) => item.project_id !== created.project_id)]);
      setSelectedId(created.project_id);
      setName("");
      setDescription("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Project could not be created");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel ide-project-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">WORLDCORE IDE / PROJECT WORKSPACE</p><h2>Project Builder X</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading || saving}>Refresh</button>
      </div>
      <p className="muted">Create and manage local project records. File generation and code execution are not enabled in this stage.</p>
      {error && <div className="alert" role="alert">{error}</div>}
      <div className="ide-project-layout">
        <form className="ide-project-form" onSubmit={(event) => void createProject(event)}>
          <h3>New project</h3>
          <label>Project name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required placeholder="e.g. Customer portal" /></label>
          <label>Description<textarea value={description} onChange={(event) => setDescription(event.target.value)} maxLength={1000} rows={3} placeholder="What will this project do?" /></label>
          <div className="ide-project-fields">
            <label>Language<select value={language} onChange={(event) => setLanguage(event.target.value)}>
              <option>TypeScript</option><option>JavaScript</option><option>Python</option><option>PHP</option><option>Java</option><option>HTML / CSS</option>
            </select></label>
            <label>Framework<input value={framework} onChange={(event) => setFramework(event.target.value)} maxLength={80} placeholder="React, FastAPI…" /></label>
          </div>
          <button type="submit" disabled={saving || !name.trim() || !language.trim()}>{saving ? "Creating…" : "Create project"}</button>
        </form>
        <div className="ide-project-list">
          <div className="subheading">Local workspace · {projects.length} projects</div>
          {loading && <p className="muted">Loading projects…</p>}
          {!loading && projects.length === 0 && <p className="muted">No projects yet. Create the first project to start your workspace.</p>}
          {projects.map((project) => (
            <button type="button" className={project.project_id === selectedId ? "ide-project-card selected" : "ide-project-card"} key={project.project_id} onClick={() => setSelectedId(project.project_id)}>
              <span><strong>{project.name}</strong><small>{project.language}{project.framework ? " · " + project.framework : ""}</small></span>
              <span className="ide-project-status">{project.status.toUpperCase()}</span>
            </button>
          ))}
          {selected && <div className="ide-project-detail">
            <p className="eyebrow">PROJECT DETAILS</p>
            <h3>{selected.name}</h3>
            <p>{selected.description || "No description provided."}</p>
            <dl><dt>Project ID</dt><dd>{selected.project_id}</dd><dt>Workspace</dt><dd>{selected.workspace_id}</dd><dt>Language</dt><dd>{selected.language}</dd><dt>Framework</dt><dd>{selected.framework || "Not selected"}</dd><dt>Status</dt><dd>{selected.status}</dd><dt>Created</dt><dd>{new Date(selected.created_at).toLocaleString()}</dd></dl>
          </div>}
        </div>
      </div>
      <p className="ide-project-safety">LOCAL METADATA REGISTRY · SQLite persistence · No project directories or source files created · No compiler or user code executed.</p>
    </section>
  );
}
