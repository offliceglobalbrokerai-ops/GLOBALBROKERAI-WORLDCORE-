import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, setAccountToken, type AccountUser, type IDEProject, type IDEProjectFile, type IDEProjectFileVersion } from "./api";


function escapeEditorHtml(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function highlightEditorSource(source: string): string {
  const tokens = /(\/\*[\s\S]*?\*\/|\/\/[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b(?:const|let|var|function|return|if|else|for|while|class|extends|new|import|from|export|default|async|await|try|catch|finally|throw|interface|type|enum|public|private|static|def|pass|in|not|and|or|None|True|False|self|print|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|CREATE|TABLE|JOIN|ON|AS)\b|\b\d+(?:\.\d+)?\b|<\/?[A-Za-z][^>]*>|[{}()[\];,.])/g;
  return source.split(tokens).map((part) => {
    if (!part) return "";
    let color = "";
    if (/^(\/\/|\/\*|#)/.test(part)) color = "#7f9b86";
    else if (/^["'`]/.test(part)) color = "#d9b477";
    else if (/^<\/?[A-Za-z]/.test(part)) color = "#78b9e8";
    else if (/^\d/.test(part)) color = "#c5a4e8";
    else if (/^(?:const|let|var|function|return|if|else|for|while|class|extends|new|import|from|export|default|async|await|try|catch|finally|throw|interface|type|enum|public|private|static|def|pass|in|not|and|or|None|True|False|self|print|SELECT|FROM|WHERE|INSERT|UPDATE|DELETE|CREATE|TABLE|JOIN|ON|AS)$/.test(part)) color = "#83b8ed";
    else if (/^[{}()[\];,.]$/.test(part)) color = "#aab7c5";
    const safe = escapeEditorHtml(part);
    return color ? `<span style="color:${color}">${safe}</span>` : safe;
  }).join("");
}

function getLocalEditorSuggestions(language: string, prefix: string): string[] {
  const common = ["return", "const", "let", "function", "if", "else", "for", "while", "class", "try", "catch", "async", "await"];
  const byLanguage: Record<string, string[]> = {
    Python: ["def", "class", "return", "if", "elif", "else", "for", "while", "import", "from", "as", "try", "except", "finally", "with", "async", "await", "yield", "lambda", "self", "print", "True", "False", "None"],
    JavaScript: [...common, "var", "new", "this", "import", "export", "default", "throw", "typeof", "console", "Promise", "map", "filter", "reduce"],
    TypeScript: [...common, "interface", "type", "enum", "implements", "public", "private", "readonly", "unknown", "string", "number", "boolean", "import", "export", "default", "console", "Promise"],
    "React JSX": [...common, "useState", "useEffect", "useMemo", "useCallback", "useRef", "props", "return", "className"],
    "React TSX": [...common, "interface", "type", "useState", "useEffect", "useMemo", "useCallback", "useRef", "props", "className"],
    CSS: ["display", "flex", "grid", "position", "relative", "absolute", "fixed", "width", "height", "margin", "padding", "color", "background", "border", "align-items", "justify-content"],
    HTML: ["div", "main", "section", "header", "footer", "nav", "button", "input", "label", "form", "article", "aside", "script", "style"]
  };
  const choices = byLanguage[language] ?? [];
  const normalized = prefix.toLowerCase();
  return [...new Set(choices)].filter((item) => item.toLowerCase().startsWith(normalized) && item !== prefix).slice(0, 6);
}

export default function ProjectBuilderPanel() {
  const [account, setAccount] = useState<AccountUser | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [authChecking, setAuthChecking] = useState(true);
  const [projects, setProjects] = useState<IDEProject[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("TypeScript");
  const [framework, setFramework] = useState("React");
  const [files, setFiles] = useState<IDEProjectFile[]>([]);
  const [workspaceReady, setWorkspaceReady] = useState(false);
  const [filesLoading, setFilesLoading] = useState(false);
  const [activeFilePath, setActiveFilePath] = useState("");
  const [fileContent, setFileContent] = useState("");
  const [fileBusy, setFileBusy] = useState(false);
  const [fileMessage, setFileMessage] = useState("");
  const [renamePath, setRenamePath] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [fileVersions, setFileVersions] = useState<IDEProjectFileVersion[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [restoringVersion, setRestoringVersion] = useState("");
  const [editorSearch, setEditorSearch] = useState("");
  const [editorScrollTop, setEditorScrollTop] = useState(0);
  const [editorScrollLeft, setEditorScrollLeft] = useState(0);
  const [editorCursor, setEditorCursor] = useState(0);
  const editorRef = useRef<HTMLTextAreaElement>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const selected = projects.find((project) => project.project_id === selectedId) ?? null;

  const editorLineCount = Math.max(1, fileContent.split("\n").length);
  const editorLanguage = (() => {
    const extension = activeFilePath.split(".").pop()?.toLowerCase() ?? "";
    const languages: Record<string, string> = {
      py: "Python", js: "JavaScript", jsx: "React JSX", ts: "TypeScript",
      tsx: "React TSX", html: "HTML", htm: "HTML", css: "CSS",
      json: "JSON", md: "Markdown", sh: "Shell", yml: "YAML", yaml: "YAML",
      xml: "XML", sql: "SQL", java: "Java", php: "PHP", rs: "Rust", go: "Go"
    };
    return languages[extension] ?? "Plain text";
  })();
  const editorSearchCount = editorSearch
    ? fileContent.toLocaleLowerCase().split(editorSearch.toLocaleLowerCase()).length - 1
    : 0;
  const editorSuggestionPrefix = fileContent.slice(0, editorCursor).match(/[A-Za-z_$][\w$]*$/)?.[0] ?? "";
  const editorSuggestions = editorSuggestionPrefix.length >= 2
    ? getLocalEditorSuggestions(editorLanguage, editorSuggestionPrefix)
    : [];

  function formatJsonFile() {
    try {
      const formatted = JSON.stringify(JSON.parse(fileContent), null, 2);
      setFileContent(fileContent.endsWith("\n") ? formatted + "\n" : formatted);
      setEditorCursor(0);
      setFileMessage("JSON formatted locally · no code executed");
    } catch (reason) {
      setFileMessage(reason instanceof Error ? `JSON format error: ${reason.message}` : "Invalid JSON · formatting cancelled");
    }
  }

  function findEditorMatch(direction: 1 | -1) {
    const editor = editorRef.current;
    if (!editor || !editorSearch) return;
    const source = fileContent.toLocaleLowerCase();
    const needle = editorSearch.toLocaleLowerCase();
    const start = direction > 0 ? editor.selectionEnd : Math.max(0, editor.selectionStart - 1);
    let match = direction > 0 ? source.indexOf(needle, start) : source.lastIndexOf(needle, start);
    if (match < 0) match = direction > 0 ? source.indexOf(needle) : source.lastIndexOf(needle);
    if (match < 0) return;
    editor.focus();
    editor.setSelectionRange(match, match + editorSearch.length);
  }

  function applyEditorSuggestion(suggestion: string) {
    const editor = editorRef.current;
    const cursor = editor?.selectionStart ?? editorCursor;
    const prefix = fileContent.slice(0, cursor).match(/[A-Za-z_$][\w$]*$/)?.[0] ?? "";
    if (!prefix) return;
    const start = cursor - prefix.length;
    const next = fileContent.slice(0, start) + suggestion + fileContent.slice(cursor);
    const nextCursor = start + suggestion.length;
    setFileContent(next);
    setEditorCursor(nextCursor);
    requestAnimationFrame(() => {
      editorRef.current?.focus();
      editorRef.current?.setSelectionRange(nextCursor, nextCursor);
    });
  }

  function handleEditorKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    const editor = event.currentTarget;
    if (event.key === "Tab" && editorSuggestions.length > 0) {
      event.preventDefault();
      applyEditorSuggestion(editorSuggestions[0]);
      return;
    }
    if (event.key === "Tab") {
      event.preventDefault();
      const start = editor.selectionStart;
      const end = editor.selectionEnd;
      const next = fileContent.slice(0, start) + "  " + fileContent.slice(end);
      setFileContent(next);
      requestAnimationFrame(() => editor.setSelectionRange(start + 2, start + 2));
      return;
    }
    if (event.key === "Enter") {
      const start = editor.selectionStart;
      const lineStart = fileContent.lastIndexOf("\n", start - 1) + 1;
      const indent = fileContent.slice(lineStart, start).match(/^\s*/)?.[0] ?? "";
      const insertion = "\n" + indent;
      event.preventDefault();
      setFileContent(fileContent.slice(0, start) + insertion + fileContent.slice(editor.selectionEnd));
      requestAnimationFrame(() => editor.setSelectionRange(start + insertion.length, start + insertion.length));
    }
  }

  async function refresh() {
    setError("");
    setLoading(true);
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

  async function loadFiles(projectId: string) {
    setFilesLoading(true);
    setFileMessage("");
    try {
      const result = await api.projectFiles(projectId);
      setFiles(result.files);
      setWorkspaceReady(true);
      if (activeFilePath && !result.files.some((item) => item.path === activeFilePath)) {
        setActiveFilePath("");
        setFileContent("");
      }
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "Workspace unavailable";
      setFiles([]);
      setWorkspaceReady(false);
      if (!message.toLowerCase().includes("not initialized")) setFileMessage(message);
    } finally {
      setFilesLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        const user = await api.currentAccount();
        if (!active) return;
        setAccount(user);
        await refresh();
      } catch {
        setAccountToken(null);
        if (active) setAccount(null);
      } finally {
        if (active) setAuthChecking(false);
      }
    }
    void bootstrap();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!account || !selectedId) {
      setFiles([]);
      setWorkspaceReady(false);
      setActiveFilePath("");
      setFileContent("");
      setFileVersions([]);
      return;
    }
    let active = true;
    setFiles([]);
    setWorkspaceReady(false);
    setActiveFilePath("");
    setFileContent("");
    setFileVersions([]);
    setFileMessage("");
    void api.projectFiles(selectedId).then((result) => {
      if (!active) return;
      setFiles(result.files);
      setWorkspaceReady(true);
      setFileMessage("");
    }).catch((reason: unknown) => {
      if (!active) return;
      const message = reason instanceof Error ? reason.message : "Workspace unavailable";
      setFiles([]);
      setWorkspaceReady(false);
      if (!message.toLowerCase().includes("not initialized")) setFileMessage(message);
    });
    return () => { active = false; };
  }, [selectedId, account?.user_id]);

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || !password) return;
    setSaving(true);
    setError("");
    try {
      if (authMode === "register") {
        await api.registerAccount({
          email: email.trim(),
          display_name: displayName.trim(),
          password
        });
      }
      const user = await api.loginAccount({ email: email.trim(), password });
      setAccount(user);
      setPassword("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Account authentication failed");
    } finally {
      setSaving(false);
    }
  }

  async function logout() {
    setSaving(true);
    try {
      await api.logoutAccount();
    } catch {
      setAccountToken(null);
    } finally {
      setAccount(null);
      setProjects([]);
      setSelectedId("");
      setFiles([]);
      setWorkspaceReady(false);
      setActiveFilePath("");
      setFileContent("");
      setSaving(false);
    }
  }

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

  async function initializeWorkspace() {
    if (!selectedId) return;
    setFileBusy(true);
    setFileMessage("");
    try {
      await api.initializeProjectWorkspace(selectedId);
      await loadFiles(selectedId);
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "Workspace could not be initialized");
    } finally {
      setFileBusy(false);
    }
  }

  async function loadFileHistory(projectId: string, path: string) {
    setHistoryLoading(true);
    try {
      const result = await api.projectFileHistory(projectId, path);
      setFileVersions(result.versions);
    } catch (reason) {
      setFileVersions([]);
      setFileMessage(reason instanceof Error ? reason.message : "File history unavailable");
    } finally {
      setHistoryLoading(false);
    }
  }

  async function restoreFileVersion(version: IDEProjectFileVersion) {
    if (!selectedId || !activeFilePath) return;
    if (!window.confirm(`Restore saved version from ${new Date(version.created_at).toLocaleString()}? Current content will be saved as another version.`)) return;
    setRestoringVersion(version.version_id);
    setFileBusy(true);
    setFileMessage("");
    try {
      const result = await api.restoreProjectFileVersion(selectedId, activeFilePath, version.version_id);
      const current = await api.readProjectFile(selectedId, activeFilePath);
      setFileContent(current.content);
      setEditorCursor(0);
      await loadFileHistory(selectedId, activeFilePath);
      setFileMessage(`Version restored · ${result.size} bytes`);
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "File version could not be restored");
    } finally {
      setFileBusy(false);
      setRestoringVersion("");
    }
  }

  async function openFile(path: string) {
    if (!selectedId) return;
    setFileBusy(true);
    setFileMessage("");
    try {
      const result = await api.readProjectFile(selectedId, path);
      setActiveFilePath(result.path);
      setFileContent(result.content);
      setEditorCursor(0);
      setEditorSearch("");
      setEditorScrollTop(0);
      await loadFileHistory(selectedId, result.path);
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "File could not be opened");
    } finally {
      setFileBusy(false);
    }
  }

  async function renameFile() {
    if (!selectedId || !activeFilePath || !renamePath.trim()) return;
    const sourcePath = activeFilePath;
    const destinationPath = renamePath.trim();
    setFileBusy(true);
    setFileMessage("");
    try {
      await api.renameProjectFile(selectedId, sourcePath, destinationPath);
      const result = await api.projectFiles(selectedId);
      setFiles(result.files);
      setActiveFilePath(destinationPath);
      setFileVersions([]);
      setRenamePath("");
      setRenaming(false);
      setFileMessage("File renamed");
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "File could not be renamed");
    } finally {
      setFileBusy(false);
    }
  }

  async function deleteFile() {
    if (!selectedId || !activeFilePath) return;
    if (!window.confirm(`Delete ${activeFilePath}? This cannot be undone.`)) return;
    setFileBusy(true);
    setFileMessage("");
    try {
      await api.deleteProjectFile(selectedId, activeFilePath);
      setActiveFilePath("");
      setFileContent("");
      setEditorCursor(0);
      setFileVersions([]);
      setRenamePath("");
      setRenaming(false);
      await loadFiles(selectedId);
      setFileMessage("File deleted");
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "File could not be deleted");
    } finally {
      setFileBusy(false);
    }
  }

  async function saveFile() {
    if (!selectedId || !activeFilePath.trim()) return;
    setFileBusy(true);
    setFileMessage("");
    try {
      await api.writeProjectFile(selectedId, activeFilePath.trim(), fileContent);
      await loadFiles(selectedId);
      await loadFileHistory(selectedId, activeFilePath.trim());
      setFileMessage("Saved · previous content preserved in history");
    } catch (reason) {
      setFileMessage(reason instanceof Error ? reason.message : "File could not be saved");
    } finally {
      setFileBusy(false);
    }
  }

  return (
    <section className="panel ide-project-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">WORLDCORE IDE / PROJECT WORKSPACE</p><h2>Project Builder X</h2></div>
        {account && <button className="secondary" onClick={() => void refresh()} disabled={loading || saving}>Refresh</button>}
      </div>
      {error && <div className="alert" role="alert">{error}</div>}
      {authChecking ? <p className="muted">Checking account session…</p> : !account ? (
        <div className="ide-account-gate">
          <div><p className="eyebrow">PRIVATE WORKSPACE</p><h3>{authMode === "login" ? "Sign in to WORLDCORE" : "Create your WORLDCORE account"}</h3>
            <p className="muted">Projects and source files are private to the signed-in account. Sign in to open your workspace.</p></div>
          <form className="ide-project-form" onSubmit={(event) => void submitAuth(event)}>
            {authMode === "register" && <label>Display name<input value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={120} required /></label>}
            <label>Email<input type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} maxLength={254} required /></label>
            <label>Password<input type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={authMode === "register" ? 12 : 1} maxLength={1024} required /></label>
            <button type="submit" disabled={saving || !email.trim() || !password || (authMode === "register" && !displayName.trim())}>{saving ? "Please wait…" : authMode === "login" ? "Sign in" : "Create account"}</button>
          </form>
          <button className="text-button" type="button" onClick={() => { setError(""); setAuthMode(authMode === "login" ? "register" : "login"); }}>
            {authMode === "login" ? "Create a new account" : "I already have an account"}
          </button>
        </div>
      ) : (
        <>
          <div className="ide-account-bar"><span><strong>{account.display_name}</strong><small>{account.email}</small></span><button className="secondary" onClick={() => void logout()} disabled={saving}>Sign out</button></div>
          <p className="muted">Create projects and edit UTF-8 text files in your private local workspace. Code execution and compiler access are not enabled.</p>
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
              <div className="subheading">Private workspace · {projects.length} projects</div>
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
                <dl><dt>Project ID</dt><dd>{selected.project_id}</dd><dt>Language</dt><dd>{selected.language}</dd><dt>Framework</dt><dd>{selected.framework || "Not selected"}</dd><dt>Status</dt><dd>{selected.status}</dd><dt>Created</dt><dd>{new Date(selected.created_at).toLocaleString()}</dd></dl>
              </div>}
            </div>
          </div>
          {selected && <section className="ide-file-workspace">
            <div className="ide-file-heading"><div><p className="eyebrow">PROJECT FILES</p><h3>File Explorer & Text Editor</h3></div>
              {workspaceReady && <button className="secondary" onClick={() => void loadFiles(selectedId)} disabled={filesLoading || fileBusy}>Reload files</button>}
            </div>
            {!workspaceReady ? <div className="ide-workspace-init"><p className="muted">This project does not have a file workspace yet.</p><button onClick={() => void initializeWorkspace()} disabled={fileBusy}>{fileBusy ? "Preparing…" : "Initialize workspace"}</button></div> : (
              <div className="ide-file-layout">
                <aside className="ide-file-list">
                  <div className="subheading">Files · {files.length}</div>
                  {filesLoading && <p className="muted">Loading…</p>}
                  {!filesLoading && files.length === 0 && <p className="muted">No files. Create one in the editor.</p>}
                  {files.map((file) => <button type="button" key={file.path} className={file.path === activeFilePath ? "ide-file-entry active" : "ide-file-entry"} onClick={() => void openFile(file.path)}>{file.path}<small>{file.size.toLocaleString()} B</small></button>)}
                </aside>
                <div className="ide-editor">
                  <label>Relative file path<input value={activeFilePath} onChange={(event) => setActiveFilePath(event.target.value)} maxLength={512} placeholder="src/main.py" /></label>
                  {renaming && <label>New file path<input value={renamePath} onChange={(event) => setRenamePath(event.target.value)} maxLength={512} placeholder="src/renamed.py" /></label>}
                  <div className="ide-editor-toolbar">
                    <span className="ide-editor-language">{editorLanguage}</span>
                    {editorLanguage === "JSON" && <button type="button" className="secondary" onClick={formatJsonFile} disabled={!activeFilePath || fileBusy}>Format JSON</button>}
                    <label className="ide-editor-search"><span>Find</span><input aria-label="Find in file" value={editorSearch} onChange={(event) => setEditorSearch(event.target.value)} placeholder="Search in current file" /></label>
                    <span className="ide-editor-match-count">{editorSearchCount} matches</span>
                    <button type="button" className="secondary" onClick={() => findEditorMatch(-1)} disabled={!editorSearchCount}>Previous</button>
                    <button type="button" className="secondary" onClick={() => findEditorMatch(1)} disabled={!editorSearchCount}>Next</button>
                  </div>
                  <div className="ide-code-editor">
                    <div className="ide-line-numbers" aria-hidden="true" style={{ transform: `translateY(-${editorScrollTop}px)` }}>
                      {Array.from({ length: editorLineCount }, (_, index) => <span key={index}>{index + 1}</span>)}
                    </div>
                    <div style={{ position: "relative", minWidth: 0, minHeight: 0, overflow: "hidden" }}>
                      <pre aria-hidden="true" style={{ position: "absolute", inset: 0, margin: 0, padding: 10, overflow: "visible", width: "max-content", minWidth: "100%", color: "#e8edf5", font: "11px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace", whiteSpace: "pre", tabSize: 2, pointerEvents: "none", transform: `translate(-${editorScrollLeft}px, -${editorScrollTop}px)` }}>{fileContent ? <span dangerouslySetInnerHTML={{ __html: highlightEditorSource(fileContent) }} /> : <span style={{ color: "#718194" }}>Write UTF-8 source or text here…</span>}</pre>
                      <textarea ref={editorRef} value={fileContent} onChange={(event) => { setFileContent(event.currentTarget.value); setEditorCursor(event.currentTarget.selectionStart); }} onKeyDown={handleEditorKeyDown} onKeyUp={(event) => setEditorCursor(event.currentTarget.selectionStart)} onClick={(event) => setEditorCursor(event.currentTarget.selectionStart)} onScroll={(event) => { setEditorScrollTop(event.currentTarget.scrollTop); setEditorScrollLeft(event.currentTarget.scrollLeft); }} rows={18} maxLength={1_000_000} spellCheck={false} wrap="off" aria-label="Source code editor" placeholder="" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", color: "transparent", WebkitTextFillColor: "transparent", caretColor: "#f4f7fb", background: "transparent", zIndex: 1 }} />
                    </div>
                  </div>
                  {editorSuggestions.length > 0 && (
                    <div className="ide-editor-suggestions" role="group" aria-label="Local code completion suggestions">
                      <span>Local suggestions · Tab accepts</span>
                      {editorSuggestions.map((suggestion) => (
                        <button key={suggestion} type="button" className="secondary" onMouseDown={(event) => event.preventDefault()} onClick={() => applyEditorSuggestion(suggestion)}>{suggestion}</button>
                      ))}
                    </div>
                  )}
                  {activeFilePath && !renaming && (
                    <div className="ide-file-history">
                      <div className="ide-file-history-heading">
                        <strong>Version history</strong>
                        <span>{historyLoading ? "Loading…" : `${fileVersions.length} saved versions`}</span>
                      </div>
                      {fileVersions.length === 0 && !historyLoading
                        ? <p className="muted">No previous versions yet. Save changes to create the first revision.</p>
                        : <ul>
                            {fileVersions.map((version) => (
                              <li key={version.version_id}>
                                <span><strong>{new Date(version.created_at).toLocaleString()}</strong><small>{version.size.toLocaleString()} bytes</small></span>
                                <button className="secondary" onClick={() => void restoreFileVersion(version)} disabled={fileBusy}>
                                  {restoringVersion === version.version_id ? "Restoring…" : "Restore"}
                                </button>
                              </li>
                            ))}
                          </ul>}
                    </div>
                  )}
                  <div className="ide-editor-actions">
                    <button onClick={() => { setActiveFilePath(""); setFileContent(""); setFileVersions([]); setEditorSearch(""); setEditorScrollTop(0); setRenaming(false); setRenamePath(""); setFileMessage(""); }} disabled={fileBusy}>New file</button>
                    {activeFilePath && !renaming && <button className="secondary" onClick={() => { setRenamePath(activeFilePath); setRenaming(true); }} disabled={fileBusy}>Rename</button>}
                    {renaming && <><button className="secondary" onClick={() => { setRenaming(false); setRenamePath(""); }} disabled={fileBusy}>Cancel rename</button><button onClick={() => void renameFile()} disabled={fileBusy || !renamePath.trim()}>Confirm rename</button></>}
                    {activeFilePath && !renaming && <button className="danger" onClick={() => void deleteFile()} disabled={fileBusy}>Delete file</button>}
                    <button onClick={() => void saveFile()} disabled={fileBusy || !activeFilePath.trim()}>{fileBusy ? "Saving…" : "Save file"}</button>
                  </div>
                </div>
              </div>
            )}
            {fileMessage && <p className="ide-file-message" role="status">{fileMessage}</p>}
            <p className="ide-project-safety">PRIVATE ACCOUNT WORKSPACE · Relative paths only · UTF-8 text files up to 1 MB · Symlinks and path traversal rejected · No code execution.</p>
          </section>}
        </>
      )}
    </section>
  );
}
