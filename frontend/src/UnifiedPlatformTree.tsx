import { useEffect, useMemo, useState } from "react";
import "./UnifiedPlatformTree.css";

type Node = { id: string; title: string; description: string; children: string[] };
type Branch = { name: string; head_sha: string; category: string; status: string; verified: boolean };
type PullRequest = { number: number; title: string; draft: boolean; head_branch: string; base_branch: string; html_url: string; status: string };
type Submodule = { name: string; path: string; url: string; branch: string; integration_status: string; verified: boolean };
type Inventory = { snapshot: { branch_count: number; open_pull_request_count: number; submodule_count: number }; branches: Branch[]; pull_requests: PullRequest[]; submodules: Submodule[] };
const modules: Node[] = [
  { id: "control", title: "00 · CONTROL CENTER", description: "Centrální evidence, závislosti a dokončení", children: ["Unified registry", "Evidence větví a PR", "Mapa závislostí", "Unfinished Work Register", "Testovací a bezpečnostní důkazy"] },
  { id: "omega", title: "01 · OMEGA – CENTRAL BRAIN", description: "Samostatný řídicí mozek platformy", children: ["Central Control Plane", "Decision Center", "Governance & Security", "Execution & Automation", "Evidence & Subfunction Control", "Další funkce OMEGA – inventura názvů a ID"] },
  { id: "orchestrator", title: "02 · AI ORCHESTRATOR", description: "16 hlavních funkcí × 500 podfunkcí = cíl 8 000", children: ["001 · Model Manager – 500 (název vyžaduje vyřešení konfliktu)", "002 · Agent Manager – 500", "003 · Task Manager – 500", "004 · Workflow Engine – 500", "005 · Scheduler – 500", "006 · Plugin Router – 500", "007 · Memory Manager – 500", "008 · Tool Execution – 500", "009–016 · názvy a implementace k ověření"] },
  { id: "kernel", title: "03 · WORLDCORE KERNEL", description: "Lokální runtime, schopnosti, persistence a adaptéry", children: ["Runtime & lifecycle", "Capability registry", "Kernel Store & migrations", "Health & recovery", "OS and device adapters"] },
  { id: "security", title: "04 · SECURITY & GOVERNANCE", description: "Identita, oprávnění, izolace a audit", children: ["Identity & authentication", "Tenant isolation", "Permissions & policy", "Audit & evidence", "Sandbox & revocation"] },
  { id: "products", title: "05 · PRODUCT MODULES", description: "Samostatné produktové moduly propojené společnými API", children: ["AI Personal X", "Business OS", "Plugin Hub", "PICO Intelligence", "Workspace & collaboration", "Education & work", "Marketplace & communications"] },
  { id: "global", title: "06 · GLOBAL SERVICES", description: "Mezinárodní účty, trhy, data a obchodní služby", children: ["Accounts & organizations", "Jurisdictions & localization", "Currencies & markets", "Payments & entitlements", "Storage, cloud & data"] },
  { id: "interfaces", title: "07 · INTERFACES", description: "Uživatelské a integrační rozhraní", children: ["Public API & SDK", "Frontend & design system", "Termux / desktop / server bridges", "External integrations"] },
  { id: "quality", title: "08 · QUALITY & OPERATIONS", description: "Testování, diagnostika a provoz", children: ["Unit / integration / regression tests", "Security & tenant tests", "Diagnostics & observability", "Install / upgrade / recovery", "Release evidence"] },
];

const labels: Record<string, string> = {
  "agent-workstream": "Agent workstreams", "workstream": "Work branches", "omega": "OMEGA",
  "ai-orchestrator": "AI Orchestrator", "kernel-security": "Kernel & security",
  "plugin-hub": "Plugin Hub", "ai-personal": "AI Personal", "intelligence-pico": "PICO & intelligence",
  "business-commerce": "Business & commerce", "platform-integration": "Platform integration",
  "quality-security-remediation": "Quality & security fixes", "other-needs-classification": "Needs classification"
};

export default function UnifiedPlatformTree() {
  const [inventory, setInventory] = useState<Inventory | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({ control: true, omega: true, orchestrator: true });
  const [selected, setSelected] = useState("");
  useEffect(() => {
    let active = true;
    fetch("/data/UNIFIED_PLATFORM_INVENTORY.json")
      .then((response) => { if (!response.ok) throw new Error("Inventory file is not available"); return response.json() as Promise<Inventory>; })
      .then((value) => { if (active) setInventory(value); })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : "Cannot load inventory"); });
    return () => { active = false; };
  }, []);
  const filteredBranches = useMemo(() => (inventory?.branches ?? []).filter((item) => item.name.toLowerCase().includes(query.toLowerCase())), [inventory, query]);
  const filteredPrs = useMemo(() => (inventory?.pull_requests ?? []).filter((item) => (item.title + " " + item.head_branch + " " + item.base_branch).toLowerCase().includes(query.toLowerCase())), [inventory, query]);
  const filteredModules = modules.filter((item) => (item.title + " " + item.description + " " + item.children.join(" ")).toLowerCase().includes(query.toLowerCase()));
  function toggle(id: string) { setOpen((current) => ({ ...current, [id]: !current[id] })); }
  function expandAll() { setOpen(Object.fromEntries(["source-branches", "pull-requests", "submodules", ...modules.map((item) => item.id)].map((id) => [id, true]))); }
  function collapseAll() { setOpen({}); }

  return <section className="panel unified-tree-panel" aria-label="Unified platform tree">
    <div className="panel-heading"><div><p className="eyebrow">GLOBALBROKERAI / WORLD CORE X</p><h2>Unified Platform Tree</h2><p className="muted">Jeden strom pro celý ekosystém. Každá položka zůstává samostatně evidovaná.</p></div><span className="tag">INVENTORY</span></div><p className="muted"><a href="/docs/INTEGRATION_DEPENDENCY_AUDIT.md">Otevřít audit závislostí a konfliktů všech PR</a></p>
    <div className="unified-tree-stats">
      <div><strong>{inventory?.snapshot.branch_count ?? "—"}</strong><span>Branches</span></div>
      <div><strong>{inventory?.snapshot.open_pull_request_count ?? "—"}</strong><span>Open PRs</span></div>
      <div><strong>{inventory?.snapshot.submodule_count ?? "—"}</strong><span>Components</span></div>
    </div>
    <div className="unified-tree-toolbar">
      <input aria-label="Search tree" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Hledat funkci, větev, PR nebo komponentu…" />
      <button type="button" className="secondary" onClick={expandAll}>Rozbalit vše</button>
      <button type="button" className="secondary" onClick={collapseAll}>Sbalit vše</button>
    </div>
    {error && <p className="hint" role="alert">{error}</p>}
    {!inventory && !error && <p className="muted">Načítám inventuru GitHubu…</p>}
    <div className="unified-tree">
      {filteredModules.map((item) => <div className="tree-group" key={item.id}>
        <button type="button" className={selected === item.id ? "tree-node selected" : "tree-node"} onClick={() => { toggle(item.id); setSelected(item.id); }}>
          <span className="tree-folder">{open[item.id] ? "▾" : "▸"}</span><span className="tree-folder-icon">▰</span><span className="tree-node-copy"><strong>{item.title}</strong><small>{item.description}</small></span><span className="tree-state">NEOVĚŘENO</span>
        </button>
        {open[item.id] && <div className="tree-children">{item.children.map((child, index) => <button type="button" key={child} className={selected === item.id + index ? "tree-leaf selected" : "tree-leaf"} onClick={() => setSelected(item.id + index)}><span>◇</span>{child}<small>inventura / stav k ověření</small></button>)}</div>}
      </div>)}
      <div className="tree-group">
        <button type="button" className="tree-node" onClick={() => toggle("source-branches")}><span className="tree-folder">{open["source-branches"] ? "▾" : "▸"}</span><span className="tree-folder-icon">▰</span><span className="tree-node-copy"><strong>09 · SOURCE BRANCHES</strong><small>Všechny nalezené zdrojové větve</small></span><span className="tree-count">{filteredBranches.length}</span></button>
        {open["source-branches"] && <div className="tree-children">{Object.entries(labels).map(([category, label]) => {
          const items = filteredBranches.filter((item) => item.category === category);
          if (!items.length) return null;
          return <details className="tree-details" key={category}><summary>{label} <span>{items.length}</span></summary>{items.map((item) => <a className="tree-leaf-link" key={item.name} href={`https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/tree/${item.name}`} target="_blank" rel="noreferrer"><span>◇</span><span>{item.name}<small>{item.head_sha.slice(0, 10)} · {item.status} · not validated</small></span></a>)}</details>;
        })}</div>}
      </div>
      <div className="tree-group">
        <button type="button" className="tree-node" onClick={() => toggle("pull-requests")}><span className="tree-folder">{open["pull-requests"] ? "▾" : "▸"}</span><span className="tree-folder-icon">▰</span><span className="tree-node-copy"><strong>10 · PULL REQUESTS</strong><small>Otevřené návrhy změn a jejich cílové větve</small></span><span className="tree-count">{filteredPrs.length}</span></button>
        {open["pull-requests"] && <div className="tree-children">{filteredPrs.map((item) => <a className="tree-leaf-link" key={item.number} href={item.html_url} target="_blank" rel="noreferrer"><span>◇</span><span>#{item.number} · {item.title}<small>{item.head_branch} → {item.base_branch} · {item.draft ? "DRAFT" : "OPEN"} · review required</small></span></a>)}</div>}
      </div>
      <div className="tree-group">
        <button type="button" className="tree-node" onClick={() => toggle("submodules")}><span className="tree-folder">{open.submodules ? "▾" : "▸"}</span><span className="tree-folder-icon">▰</span><span className="tree-node-copy"><strong>11 · COMPONENT REPOSITORIES</strong><small>Samostatné repozitáře zachované jako moduly</small></span><span className="tree-count">{inventory?.submodules.length ?? "—"}</span></button>
        {open.submodules && <div className="tree-children">{inventory?.submodules.map((item) => <a className="tree-leaf-link" key={item.path} href={item.url} target="_blank" rel="noreferrer"><span>◇</span><span>{item.name}<small>{item.path} · {item.branch} · inventory only</small></span></a>)}</div>}
      </div>
    </div>
    <div className="unified-tree-legend"><span>VERIFIED = ověřeno testy</span><span>AWAITING VALIDATION = čeká na testy</span><span>INVENTORY ONLY = nalezeno, neintegrováno</span></div>
  </section>;
}
