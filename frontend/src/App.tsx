import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type EntitlementCatalogue, type Plugin, type Task } from "./api";
import PicoPanel from "./PicoPanel";
import IntelligencePanel from "./IntelligencePanel";
import SalesCatalogue from "./SalesCatalogue";
import ConsumerEcosystem from "./ConsumerEcosystem";
import GlobalEntry from "./GlobalEntry";
import WorkforcePanel from "./WorkforcePanel";
import BusinessOSPanel from "./BusinessOSPanel";
import Core1Explorer from "./Core1Explorer";
import KernelRuntimePanel from "./KernelRuntimePanel";

type Snapshot = {
  healthy: boolean;
  providers: string[];
  tasks: Task[];
  modules: Array<{ module_id: string; version: string; state: string }>;
  plugins: Plugin[];
  entitlements: EntitlementCatalogue | null;
};

const empty: Snapshot = { healthy: false, providers: [], tasks: [], modules: [], plugins: [], entitlements: null };

function Dashboard() {
  const [data, setData] = useState<Snapshot>(empty);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [kernelRuntimeOpen, setKernelRuntimeOpen] = useState(false);
  const [error, setError] = useState("");
  const [prompt, setPrompt] = useState("");
  const [provider, setProvider] = useState("ollama");
  const [model, setModel] = useState("qwen2.5:latest");
  const [entryContext] = useState<{ country: string; locale: string; currency: string; customer: string } | null>(() => {
    try { const saved = localStorage.getItem("worldcore.entry.context"); return saved ? JSON.parse(saved) as { country: string; locale: string; currency: string; customer: string } : null; }
    catch { return null; }
  });

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [health, providers, tasks, modules, plugins, entitlements] = await Promise.all([
        api.health(), api.providers(), api.tasks(), api.modules(), api.plugins(), api.entitlements()
      ]);
      setData({ healthy: health.status === "ok", providers: providers.providers, tasks: tasks.tasks, modules: modules.modules, plugins: plugins.plugins, entitlements });
      if (providers.providers.length && !providers.providers.includes(provider)) setProvider(providers.providers[0]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "API connection failed");
      setData(empty);
    } finally {
      setLoading(false);
    }
  }, [provider]);

  useEffect(() => { void refresh(); }, [refresh]);

  async function submitTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!prompt.trim() || !provider || !model.trim()) return;
    setBusy(true);
    setError("");
    try {
      const task = await api.createTask({ prompt: prompt.trim(), provider, model: model.trim() });
      setPrompt("");
      await api.runTask(task.task_id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task execution failed");
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  async function runQueued(task: Task) {
    setBusy(true);
    setError("");
    try {
      await api.runTask(task.task_id);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Task execution failed");
      await refresh();
    } finally {
      setBusy(false);
    }
  }

  const counts = {
    total: data.tasks.length,
    queued: data.tasks.filter((task) => task.status === "queued").length,
    succeeded: data.tasks.filter((task) => task.status === "succeeded").length,
    failed: data.tasks.filter((task) => task.status === "failed").length
  };

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">W</span><div><strong>WORLDCORE</strong><small>LOCAL INTELLIGENCE PLATFORM</small></div></div>
        <div className="top-actions"><span className={data.healthy ? "connection online" : "connection"}><i />{data.healthy ? "API CONNECTED" : "API OFFLINE"}</span><button className="secondary" onClick={() => void refresh()} disabled={loading || busy}>Refresh</button></div>
      </header>

      <section className="intro">
        <div><p className="eyebrow">CONTROL ROOM / OVERVIEW</p><h1>Worldcore IDE</h1><p className="muted">Monitor your local intelligence runtime and explicitly execute AI tasks.</p></div>
        <div className="local-pill">LOCAL-FIRST <span>·</span> NO PAID FALLBACK</div>
      </section>

      {error && <div className="alert" role="alert">{error}</div>}

      {data.entitlements && <section className="panel entitlement-panel">
        <div className="panel-heading"><div><p className="eyebrow">PRODUCT ACCESS</p><h2>Free Core protection</h2></div><span className="status-good">PERMANENT FREE</span></div>
        <p className="muted">The core platform remains available without payment, expiry, remote licence checks or paid-provider fallback.</p>
        <div className="status-list">
          <StatusRow label="Free Core" value={data.entitlements.free_core.permanent && !data.entitlements.free_core.expires ? "Always active" : "Unavailable"} good={data.entitlements.free_core.permanent && !data.entitlements.free_core.expires} />
          <StatusRow label="Billing required for Free" value={data.entitlements.billing_required_for_free ? "Yes" : "No"} good={!data.entitlements.billing_required_for_free} />
          <StatusRow label="Remote licence validation" value={data.entitlements.remote_license_validation ? "Enabled" : "Not required"} good={!data.entitlements.remote_license_validation} />
          <StatusRow label="Premium grants" value={data.entitlements.premium.status === "partially_granted" ? "Some grants configured" : "No grants configured"} good={false} />
        </div>
        <div className="subheading">Included Free Core capabilities</div>
        <div className="chips">{data.entitlements.free_core.features.map((feature) => <span className="chip" key={feature}>{feature}</span>)}</div>
        <div className="subheading">Optional Premium catalogue</div>
        <div className="chips">{data.entitlements.premium.features.map((feature) => <span className="chip" key={feature.feature_id}>{feature.title} · {feature.grant_enabled ? "GRANTED" : "NOT GRANTED"} · {feature.implementation_status.toUpperCase()}</span>)}</div><p className="muted">{data.entitlements.premium.notice}</p>
      </section>}

      {entryContext && <div className="local-pill" style={{ marginBottom: 16 }}>ENTRY CONTEXT · {entryContext.country} · {entryContext.locale.toUpperCase()} · {entryContext.currency} · {entryContext.customer.toUpperCase()}</div>}

      <section className="metrics">
        <Metric label="Tasks" value={counts.total} />
        <Metric label="Queued" value={counts.queued} />
        <Metric label="Succeeded" value={counts.succeeded} />
        <Metric label="Failed" value={counts.failed} />
      </section>

      <Core1Explorer />
      <WorkforcePanel />
      <BusinessOSPanel />

      <section className="workspace">
        <div className="panel task-panel">
          <div className="panel-heading"><div><p className="eyebrow">AI ORCHESTRATOR</p><h2>New task</h2></div><span className="tag">EXPLICIT ROUTING</span></div>
          <form onSubmit={submitTask}>
            <label htmlFor="prompt">Prompt</label>
            <textarea id="prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Describe the task for your selected local model..." required rows={5} maxLength={100000} />
            <div className="field-row">
              <div><label htmlFor="provider">Provider</label><select id="provider" value={provider} onChange={(event) => setProvider(event.target.value)} disabled={!data.providers.length}>{data.providers.map((item) => <option key={item} value={item}>{item}</option>)}</select></div>
              <div><label htmlFor="model">Model</label><input id="model" value={model} onChange={(event) => setModel(event.target.value)} required /></div>
            </div>
            <button className="primary" type="submit" disabled={busy || !data.providers.length || !prompt.trim()}>{busy ? "Working..." : "Create and run task"}</button>
            {!data.providers.length && <p className="hint">No provider registered. Configure a local provider in the backend first.</p>}
          </form>
        </div>

        <div className="panel">
          <div className="panel-heading"><div><p className="eyebrow">RUNTIME</p><h2>System status</h2></div><span className={data.healthy ? "status-good" : "status-bad"}>{data.healthy ? "HEALTHY" : "UNAVAILABLE"}</span></div>
          <div className="status-list"><StatusRow label="FastAPI service" value={data.healthy ? "Online" : "Offline"} good={data.healthy} /><StatusRow label="AI providers" value={String(data.providers.length)} good={data.providers.length > 0} /><StatusRow label="Kernel modules" value={String(data.modules.length)} good /><StatusRow label="Plugin manifests" value={String(data.plugins.length)} good /></div>
          <div className="subheading">Registered providers</div><div className="chips">{data.providers.length ? data.providers.map((item) => <span className="chip" key={item}>{item}</span>) : <span className="muted">No providers available</span>}</div>
        </div>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading"><div><p className="eyebrow">PERSISTENT QUEUE</p><h2>Recent tasks</h2></div><span className="tag">{data.tasks.length} RECORDS</span></div>
        {loading ? <p className="muted">Loading task records...</p> : data.tasks.length === 0 ? <p className="empty">No tasks yet. Create one using the orchestrator panel.</p> : (
          <div className="table-wrap"><table><thead><tr><th>Task</th><th>Provider / model</th><th>Status</th><th>Action</th></tr></thead><tbody>
            {data.tasks.map((task) => <tr key={task.task_id}><td><strong>{task.prompt.slice(0, 72)}{task.prompt.length > 72 ? "…" : ""}</strong><small>{task.task_id}</small></td><td>{task.provider}<small>{task.model}</small></td><td><span className={`state state-${task.status}`}>{task.status}</span></td><td>{task.status === "queued" ? <button className="text-button" disabled={busy} onClick={() => void runQueued(task)}>Run</button> : <span className="muted">—</span>}</td></tr>)}
          </tbody></table></div>
        )}
      </section>

      <PicoPanel />
      <IntelligencePanel />

      <section className="panel" style={{ marginTop: 16, marginBottom: 16 }}>
        <div className="panel-heading">
          <div><p className="eyebrow">KERNEL CONTROL</p><h2>Kernel Runtime</h2><p className="muted">Centrální provozní jádro, diagnostika, integrita, události a správa modulů.</p></div>
          <button className="primary" onClick={() => setKernelRuntimeOpen((open) => !open)}>{kernelRuntimeOpen ? "Skrýt Kernel Runtime" : "Otevřít Kernel Runtime X"}</button>
        </div>
      </section>
      {kernelRuntimeOpen && <KernelRuntimePanel onClose={() => setKernelRuntimeOpen(false)} />}

      <section className="lower-grid">
        <div className="panel"><div className="panel-heading"><div><p className="eyebrow">KERNEL</p><h2>Modules</h2></div></div>{data.modules.length ? data.modules.map((item) => <div className="list-row" key={item.module_id}><strong>{item.module_id}</strong><span>{item.version} · {item.state}</span></div>) : <p className="muted">No kernel modules registered.</p>}</div>
        <div className="panel"><div className="panel-heading"><div><p className="eyebrow">EXTENSIONS</p><h2>Plugins</h2></div></div>{data.plugins.length ? data.plugins.map((item) => <div className="list-row" key={item.plugin_id}><strong>{item.plugin_id}</strong><span>{item.version} · {item.state}</span></div>) : <p className="muted">No plugins registered.</p>}</div>
      </section>
      <footer>WORLDCORE IDE · LOCAL CONTROL SURFACE · API data is served by your own backend.</footer>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <article className="metric"><span>{label}</span><strong>{value}</strong></article>;
}

function StatusRow({ label, value, good }: { label: string; value: string; good: boolean }) {
  return <div className="status-row"><span>{label}</span><strong className={good ? "status-good" : "status-bad"}>{value}</strong></div>;
}


function App() {
  const [workspaceOpen, setWorkspaceOpen] = useState(false);

  if (workspaceOpen) {
    return (
      <>
        <div className="workspace-return"><button className="home-link" onClick={() => setWorkspaceOpen(false)}>← Zpět na hlavní stránku</button><span>WORLD CORE X · PRACOVNÍ PROSTŘEDÍ</span></div>
        <Dashboard />
      </>
    );
  }

  return (
    <main className="world-home">
      <header className="home-nav">
        <a className="home-brand" href="#top" aria-label="WORLD CORE X úvod">
          <span className="home-mark">W</span><span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span>
        </a>
        <nav aria-label="Hlavní navigace">
          <a href="#platforma">Platforma</a><a href="#reseni">Řešení</a><a href="#produkty">Produkty</a><a href="#bezpecnost">Bezpečnost</a>
        </nav>
        <button className="home-nav-cta" onClick={() => setWorkspaceOpen(true)}>Otevřít platformu <span>↗</span></button>
      </header>

      <GlobalEntry onContinue={() => setWorkspaceOpen(true)} />

      <section className="home-hero" id="top">
        <div className="hero-glow" />
        <div className="hero-copy">
          <div className="home-kicker"><span className="live-dot" /> GLOBÁLNÍ DIGITÁLNÍ INFRASTRUKTURA</div>
          <h1>Jedno jádro.<br/><em>Celý svět.</em></h1>
          <p className="hero-lead">Platforma, která propojuje umělou inteligenci, data, firmy, vývojáře a digitální služby v jednom rozšiřitelném ekosystému.</p>
          <div className="hero-actions">
            <button className="home-primary" onClick={() => setWorkspaceOpen(true)}>Vstoupit do platformy <span>→</span></button>
            <a className="home-secondary" href="#platforma">Poznat WORLD CORE X <span>↓</span></a>
          </div>
          <div className="hero-proof"><span>01 / GLOBÁLNÍ ARCHITEKTURA</span><span>02 / MODULÁRNÍ SYSTÉM</span><span>03 / FREE CORE</span></div>
        </div>
        <div className="hero-visual" aria-label="Vizualizace propojeného globálního systému">
          <div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="orbit orbit-three" />
          <div className="globe-core"><span>WORLD</span><strong>CORE X</strong><small>GLOBAL SYSTEM</small></div>
          <div className="orbit-node node-a">AI</div><div className="orbit-node node-b">API</div><div className="orbit-node node-c">DATA</div><div className="orbit-node node-d">∞</div>
          <div className="visual-caption">ONE GLOBAL CORE <span>·</span> LOCAL INTELLIGENCE</div>
        </div>
        <div className="hero-bottom"><span>GLOBÁLNÍ DOSAH / LOKÁLNÍ PRAVIDLA</span><span>WORLD CORE X <b>2026</b></span></div>
      </section>

      <section className="home-statement" id="platforma">
        <div className="section-index">01 — PLATFORMA</div>
        <div><h2>Technologie bez hranic.<br/><em>Kontrola tam, kde záleží.</em></h2><p>WORLD CORE X je navržen jako společné technologické jádro s možností přizpůsobení jazykům, měnám, regionům a pravidlům jednotlivých jurisdikcí. Cílem je propojit globální ekosystém a současně respektovat místní požadavky.</p></div>
      </section>

      <section className="home-solutions" id="reseni">
        <div className="section-heading"><div><div className="section-index">02 — PRO KOHO</div><h2>Jeden ekosystém.<br/><em>Více možností.</em></h2></div><p>Od samostatných uživatelů po velké organizace. Moduly a oprávnění se přizpůsobují konkrétnímu použití.</p></div>
        <div className="solution-grid">
          <article className="solution-card"><span className="card-number">01</span><div className="solution-icon">◉</div><h3>Jednotlivci</h3><p>Osobní pracovní prostředí, AI nástroje, přehled dat a digitální služby na jednom místě.</p><a href="#produkty">Prozkoumat možnosti ↗</a></article>
          <article className="solution-card"><span className="card-number">02</span><div className="solution-icon">▦</div><h3>Firmy a organizace</h3><p>Firemní pracovní prostory, správa přístupů, týmová spolupráce a oddělené prostředí organizací.</p><a href="#produkty">Firemní řešení ↗</a></article>
          <article className="solution-card"><span className="card-number">03</span><div className="solution-icon">⌘</div><h3>Vývojáři a partneři</h3><p>API, integrační rozhraní a rozšiřování platformy pomocí modulů a pluginů.</p><a href="#produkty">Integrace a moduly ↗</a></article>
          <article className="solution-card"><span className="card-number">04</span><div className="solution-icon">◎</div><h3>Instituce a platformy</h3><p>Architektura pro více jurisdikcí, správu pravidel a postupné napojování lokálních systémů.</p><a href="#bezpecnost">Architektura ↗</a></article>
        </div>
      </section>

      <section className="home-products" id="produkty">
        <div className="section-heading"><div><div className="section-index">03 — PRODUKTOVÝ EKOSYSTÉM</div><h2>Začněte s jádrem.<br/><em>Rozšiřujte podle potřeb.</em></h2></div><p>Jednotlivé produktové oblasti mají vlastní rozsah a přístupová oprávnění. Dostupnost rozšíření závisí na dokončení a aktivaci příslušného modulu.</p></div>
        <div className="product-feature">
          <div><div className="product-label"><span className="live-dot" /> ZÁKLAD PLATFORMY</div><h3>WORLD CORE X<br/><em>Free Core</em></h3><p>Trvalý bezplatný základ platformy. Bez povinného předplatného, bez expirace a bez povinného vzdáleného ověřování licence.</p><ul><li>Globální základní architektura</li><li>Lokální-first pracovní prostředí</li><li>Základní správa účtu a organizace</li><li>Rozšiřitelná modulární struktura</li></ul><div className="free-price">ZDARMA <span>· ZÁKLADNÍ JÁDRO</span></div></div>
          <div className="product-side"><div className="product-side-top">WORLD CORE X / ACCESS</div><div className="access-ring"><span>FREE</span><strong>CORE</strong><small>ALWAYS FREE</small></div><div className="product-side-bottom"><span>NO EXPIRY</span><span>NO REQUIRED BILLING</span></div></div>
        </div>
        <div className="module-grid">
          <article><span>MODULE 01</span><h3>Personal Workspace</h3><p>Osobní digitální pracovní prostor, přehled úkolů, souborů a služeb.</p><small>OSOBNÍ PRODUKT</small></article>
          <article><span>MODULE 02</span><h3>PICO Intelligence</h3><p>Analytika, signály, souhrny a inteligentní přehledy nad dostupnými daty.</p><small>INTELIGENCE A ANALYTIKA</small></article>
          <article><span>MODULE 03</span><h3>AI Orchestration</h3><p>Řízení AI úloh, modelů, poskytovatelů a automatizovaných pracovních postupů.</p><small>AI INFRASTRUKTURA</small></article>
          <article><span>MODULE 04</span><h3>Business Workspace</h3><p>Firemní pracovní prostředí, týmy, role, organizace a řízení přístupů.</p><small>FIREMNÍ PRODUKT</small></article>
          <article><span>MODULE 05</span><h3>Global API & Integrations</h3><p>API, konektory a napojení externích aplikací, systémů a datových toků.</p><small>PRO VÝVOJÁŘE A PARTNERY</small></article>
          <article><span>MODULE 06</span><h3>Plugin Marketplace</h3><p>Distribuce, instalace a správa rozšíření s ověřováním vydavatelů a integrity.</p><small>TRŽIŠTĚ ROZŠÍŘENÍ</small></article>
          <article><span>MODULE 07</span><h3>Global Trade Intelligence</h3><p>Prostor pro obchodní přehledy, analýzu trhů a podporu mezinárodního rozhodování.</p><small>OBCHODNÍ INTELIGENCE</small></article>
          <article><span>MODULE 08</span><h3>Enterprise Governance</h3><p>Pokročilá správa identit, oprávnění, auditů, zásad a odpovědností organizací.</p><small>ENTERPRISE SLUŽBA</small></article>
          <article><span>MODULE 09</span><h3>Jurisdiction & Compliance Packs</h3><p>Regionální konfigurace pravidel, lokalizace, ochrany dat a regulatorních požadavků.</p><small>REGIONÁLNÍ MODULY</small></article>
          <article><span>MODULE 10</span><h3>White-label & Platform Partnerships</h3><p>Možnosti partnerského nasazení, integrace a přizpůsobení platformy značce partnera.</p><small>PARTNERSKÁ NABÍDKA</small></article>
        </div>
      </section>

      <ConsumerEcosystem />
      <SalesCatalogue />

      <section className="home-security" id="bezpecnost">
        <div className="security-copy"><div className="section-index">04 — DŮVĚRA A SPRÁVA</div><h2>Globální systém.<br/><em>Jasná pravidla.</em></h2><p>Bezpečnost a důvěra jsou součástí návrhu platformy. Identita, oprávnění, oddělení organizací a ověřování pluginů tvoří základ dalšího rozvoje.</p><button className="home-secondary-button" onClick={() => setWorkspaceOpen(true)}>Otevřít pracovní prostředí →</button></div>
        <div className="security-list"><div><b>01</b><span><strong>Oddělení organizací</strong><small>Tenant-scoped přístup a správa oprávnění.</small></span><i>↗</i></div><div><b>02</b><span><strong>Ověřování pluginů</strong><small>Digitální podpisy a kontrola integrity balíčků.</small></span><i>↗</i></div><div><b>03</b><span><strong>Jurisdikční pravidla</strong><small>Verzovaná pravidla a schvalovací procesy.</small></span><i>↗</i></div><div><b>04</b><span><strong>Postupné globální rozšiřování</strong><small>Lokální požadavky a regionální připravenost.</small></span><i>↗</i></div></div>
      </section>

      <section className="home-cta"><div className="section-index">05 — ZAČNĚTE</div><h2>Vaše práce.<br/><em>Jedna platforma.</em></h2><p>Vstupte do pracovního prostředí WORLD CORE X a pokračujte v práci s dostupnými funkcemi.</p><button className="home-primary" onClick={() => setWorkspaceOpen(true)}>Otevřít WORLD CORE X <span>→</span></button><small>Free Core zůstává bezplatným základem. Dostupnost jednotlivých rozšíření se může lišit.</small></section>

      <footer className="home-footer"><a className="home-brand" href="#top"><span className="home-mark">W</span><span><strong>GLOBALBROKERAI</strong><small>WORLD CORE X</small></span></a><span>GLOBÁLNÍ PLATFORMA · MODULÁRNÍ ARCHITEKTURA</span><span>© 2026 WORLD CORE X</span></footer>
    </main>
  );
}

export default App;
