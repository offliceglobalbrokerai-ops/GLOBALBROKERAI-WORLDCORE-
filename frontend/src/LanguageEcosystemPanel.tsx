import { useEffect, useState } from "react";
import { api } from "./api";

type LanguageStatus = {
  catalogue: Array<{ id: string; name: string; languages: Array<{ name: string; tools: string[] }> }>;
  toolchains: Array<{ group: string; language: string; tools: string[]; available: Array<{ command: string }>; status: string }>;
  summary: { language_groups: number; language_entries: number; toolchains_available: number; toolchains_missing: number };
  integrations: {
    ai_orchestrator: { connected: boolean; provider_count: number; providers: string[] };
    omega: { connected: boolean; registered_subfunctions: number; implemented_subfunctions: number };
    kernel: { connected: boolean; module_count: number };
    worldcore_ide: { connected: boolean };
  };
  safety: { installs_software: boolean; executes_compilers: boolean; executes_user_code: boolean; automatic_provider_fallback: boolean };
};

const statusLabel: Record<string, string> = {
  available: "AVAILABLE",
  not_installed: "NOT INSTALLED",
  not_applicable: "NO COMPILER REQUIRED"
};

export default function LanguageEcosystemPanel() {
  const [data, setData] = useState<LanguageStatus | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      setData(await api.languageEcosystem());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Language catalogue unavailable");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void refresh(); }, []);

  return (
    <section className="panel language-ecosystem-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">DEVELOPMENT TOOLCHAIN / LOCAL DISCOVERY</p><h2>Programming language ecosystem</h2></div>
        <button className="secondary" onClick={() => void refresh()} disabled={loading}>Refresh</button>
      </div>
      {loading && <p className="muted">Inspecting local toolchain availability…</p>}
      {error && <div className="alert" role="alert">{error}</div>}
      {data && <>
        <div className="language-metrics">
          <div><strong>{data.summary.language_groups}</strong><small>Language families</small></div>
          <div><strong>{data.summary.language_entries}</strong><small>Catalogue entries</small></div>
          <div><strong>{data.summary.toolchains_available}</strong><small>Available toolchains</small></div>
          <div><strong>{data.summary.toolchains_missing}</strong><small>Not installed</small></div>
        </div>
        <div className="language-integration-grid">
          <div><strong>AI Orchestrator</strong><span>{data.integrations.ai_orchestrator.connected ? "CONNECTED" : "OFFLINE"}</span><small>{data.integrations.ai_orchestrator.provider_count} explicit providers</small></div>
          <div><strong>OMEGA</strong><span>{data.integrations.omega.connected ? "CONNECTED" : "OFFLINE"}</span><small>{data.integrations.omega.implemented_subfunctions}/{data.integrations.omega.registered_subfunctions} central subfunctions implemented</small></div>
          <div><strong>Kernel</strong><span>{data.integrations.kernel.connected ? "CONNECTED" : "OFFLINE"}</span><small>{data.integrations.kernel.module_count} registered modules</small></div>
          <div><strong>WORLDCORE IDE</strong><span>{data.integrations.worldcore_ide.connected ? "CONNECTED" : "OFFLINE"}</span><small>IDE discovery surface</small></div>
        </div>
        <div className="language-family-grid">
          {data.catalogue.map((group) => (
            <article className="language-family" key={group.id}>
              <h3>{group.name}</h3>
              {group.languages.map((language) => {
                const state = data.toolchains.find((item) => item.group === group.id && item.language === language.name);
                const installed = state?.available.map((tool) => tool.command).join(", ");
                return <div className="language-entry" key={language.name}>
                  <span>{language.name}</span>
                  <small className={state?.status === "available" ? "status-good" : "muted"}>
                    {statusLabel[state?.status ?? ""] ?? "UNKNOWN"}{installed ? " · " + installed : ""}
                  </small>
                </div>;
              })}
            </article>
          ))}
        </div>
        <p className="language-safety-note">Safe discovery only: no SDK installation, compiler execution, user-code execution, or automatic AI-provider fallback.</p>
      </>}
    </section>
  );
}
