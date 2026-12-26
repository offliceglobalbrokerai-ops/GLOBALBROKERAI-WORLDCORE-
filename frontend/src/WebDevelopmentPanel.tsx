import { useEffect, useMemo, useState } from "react";
import { api, type WebDevelopmentSnapshot } from "./api";

const labels: Record<string, string> = {
  available: "AVAILABLE",
  not_installed: "NOT INSTALLED",
  not_applicable: "NO LOCAL TOOL REQUIRED"
};

export default function WebDevelopmentPanel() {
  const [data, setData] = useState<WebDevelopmentSnapshot | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<string[]>(["frontend", "backend", "engineering"]);

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      setData(await api.webDevelopment());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Web development catalogue unavailable");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void refresh(); }, []);

  const toolchains = useMemo(
    () => new Map((data?.toolchains ?? []).map((item) => [item.item, item])),
    [data]
  );

  function toggle(id: string) {
    setExpanded((current) => current.includes(id)
      ? current.filter((value) => value !== id)
      : [...current, id]);
  }

  return (
    <section className="panel web-development-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">WORLDCORE IDE / ENGINEERING WORKSPACE</p><h2>Web Development & Engineering</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      {loading && <p className="muted">Loading engineering catalogue and local toolchain status…</p>}
      {error && <div className="alert" role="alert">{error}</div>}
      {data && <>
        <p className="muted">{data.summary.items} technologies and engineering capabilities across {data.summary.sections} sections.</p>
        <div className="webdev-metrics">
          <div><strong>{data.summary.sections}</strong><small>Sections</small></div>
          <div><strong>{data.summary.groups}</strong><small>Technology groups</small></div>
          <div><strong>{data.summary.toolchain_items_available}</strong><small>Available locally</small></div>
          <div><strong>{data.summary.toolchain_items_missing}</strong><small>Not installed</small></div>
        </div>
        <div className="webdev-integrations">
          {([
            ["AI Orchestrator", data.integrations.ai_orchestrator.connected, data.integrations.ai_orchestrator.provider_count + " providers"],
            ["OMEGA", data.integrations.omega.connected, data.integrations.omega.implemented_subfunctions + "/" + data.integrations.omega.registered_subfunctions + " subfunctions"],
            ["Kernel", data.integrations.kernel.connected, data.integrations.kernel.module_count + " modules"],
            ["WORLDCORE IDE", data.integrations.worldcore_ide.connected || data.integrations.worldcore_ide.surface_available, data.integrations.worldcore_ide.connected ? "Client registered" : data.integrations.worldcore_ide.surface_available ? "API surface available" : "Unavailable"]
          ] as Array<[string, boolean, string]>).map(([name, connected, detail]) =>
            <div key={name}><strong>{name}</strong><span className={connected ? "status-good" : "status-bad"}>{connected ? (name === "WORLDCORE IDE" ? "SURFACE AVAILABLE" : "CONNECTED") : "NOT CONNECTED"}</span><small>{detail}</small></div>
          )}
        </div>
        <div className="webdev-tree">
          {data.catalogue.map((section) => (
            <article className="webdev-section" key={section.id}>
              <button className="webdev-section-toggle" onClick={() => toggle(section.id)} aria-expanded={expanded.includes(section.id)}>
                <span><strong>{section.name}</strong><small>{section.description}</small></span>
                <span>{expanded.includes(section.id) ? "−" : "+"}</span>
              </button>
              {expanded.includes(section.id) && <div className="webdev-groups">
                {section.groups.map((group) => (
                  <div className="webdev-group" key={group.id}>
                    <h3>{group.name}</h3>
                    <div className="webdev-items">
                      {group.items.map((item) => {
                        const state = toolchains.get(item.id);
                        const key = section.id + ":" + item.id;
                        return <details className="webdev-item" key={item.id}>
                          <summary><span>{item.name}<small>{item.kind}</small></span><span className={state?.status === "available" ? "status-good" : "muted"}>{labels[state?.status ?? ""] ?? "STATUS UNKNOWN"}</span></summary>
                          <p>{item.features.join(" · ")}</p>
                          <small>Local tools: {item.tools.length ? item.tools.join(", ") : "No local executable required"}</small>
                          {state?.available_tools.length ? <small className="status-good">Detected: {state.available_tools.join(", ")}</small> : null}
                        </details>;
                      })}
                    </div>
                  </div>
                ))}
              </div>}
            </article>
          ))}
        </div>
        <p className="webdev-safety">READ-ONLY DISCOVERY · No packages installed · No compiler or user code executed · No Kernel execution permission granted.</p>
      </>}
    </section>
  );
}
