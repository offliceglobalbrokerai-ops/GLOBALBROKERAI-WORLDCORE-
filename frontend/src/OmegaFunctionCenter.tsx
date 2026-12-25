import { useEffect, useMemo, useState } from "react";
import { api, type OmegaFunctionCatalog, type OmegaSubfunction } from "./api";

export default function OmegaFunctionCenter() {
  const [catalog, setCatalog] = useState<OmegaFunctionCatalog | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [selectedSubfunction, setSelectedSubfunction] = useState<OmegaSubfunction | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadCatalog() {
    setLoading(true);
    setError("");
    try {
      const result = await api.omegaFunctions();
      setCatalog(result);
      setSelectedId((current) => current || result.main_functions[0]?.function_id || "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "OMEGA function catalog unavailable");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void loadCatalog(); }, []);

  const selectedGroup = useMemo(
    () => catalog?.function_groups.find((group) => group.parent.function_id === selectedId) ?? null,
    [catalog, selectedId],
  );
  const filteredSubfunctions = useMemo(() => {
    const items = selectedGroup?.subfunctions ?? [];
    const term = query.trim().toLocaleLowerCase();
    if (!term) return items;
    return items.filter((item) =>
      item.name.toLocaleLowerCase().includes(term) ||
      item.function_id.toLocaleLowerCase().includes(term) ||
      item.status.toLocaleLowerCase().includes(term)
    );
  }, [selectedGroup, query]);

  return (
    <section className="omega-function-center" aria-labelledby="omega-functions-title">
      <div className="omega-function-heading">
        <div>
          <p className="eyebrow">OMEGA · FUNCTION CONTROL</p>
          <h3 id="omega-functions-title">Centrum hlavních funkcí</h3>
          <p className="muted">Vyber jednu z deseti hlavních funkcí a otevři její vlastní seznam podfunkcí.</p>
        </div>
        <button type="button" className="secondary" onClick={() => void loadCatalog()} disabled={loading}>
          {loading ? "Načítám…" : "Obnovit katalog"}
        </button>
      </div>

      {error && <p className="alert" role="alert">{error}</p>}
      {loading && !catalog && <p className="muted">Načítám skutečný registr OMEGA…</p>}
      {catalog && <>
        <div className="omega-function-summary">
          <div><strong>{catalog.main_functions.length}</strong><small>hlavních funkcí</small></div>
          <div><strong>{catalog.total_subfunction_count}</strong><small>registrovaných podfunkcí</small></div>
          <div><strong>{catalog.all_links_valid ? "OK" : "CHYBA"}</strong><small>kontrola vazeb</small></div>
          <div><strong>{catalog.root_function.status}</strong><small>stav centrálního kořene</small></div>
        </div>

        <div className="omega-function-grid">
          {catalog.main_functions.map((fn, index) => {
            const active = selectedId === fn.function_id;
            const group = catalog.function_groups.find((item) => item.parent.function_id === fn.function_id);
            const count = group?.subfunctions.length ?? fn.subfunction_count ?? 0;
            return (
              <button
                type="button"
                key={fn.function_id}
                className={active ? "omega-function-card active" : "omega-function-card"}
                aria-pressed={active}
                onClick={() => { setSelectedId(fn.function_id); setSelectedSubfunction(null); setQuery(""); }}
              >
                <span className="omega-function-number">{String(index + 1).padStart(2, "0")}</span>
                <strong>{fn.name}</strong>
                <small>{fn.function_id}</small>
                <span className="omega-function-card-footer">
                  <span>{count} podfunkcí</span>
                  <span>{fn.status.replaceAll("_", " ")}</span>
                </span>
              </button>
            );
          })}
        </div>

        {selectedGroup && <div className="omega-subfunction-panel">
          <div className="omega-subfunction-heading">
            <div>
              <p className="eyebrow">VYBRANÁ HLAVNÍ FUNKCE</p>
              <h4>{selectedGroup.parent.name}</h4>
              <small>{selectedGroup.parent.function_id}</small>
            </div>
            <span className={selectedGroup.validation.valid ? "status-good" : "status-bad"}>
              {selectedGroup.validation.valid ? "VAZBY OVĚŘENY" : "CHYBA VAZEB"}
            </span>
          </div>
          <div className="omega-subfunction-toolbar">
            <label htmlFor="omega-subfunction-search">Hledat podfunkci</label>
            <input id="omega-subfunction-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Název nebo ID podfunkce…" />
            <small>Zobrazeno {filteredSubfunctions.length} / {selectedGroup.subfunctions.length}</small>
          </div>
          <div className="omega-subfunction-list">
            {filteredSubfunctions.map((item) => (
              <button
                type="button"
                key={item.function_id}
                className={selectedSubfunction?.function_id === item.function_id ? "omega-subfunction-row active" : "omega-subfunction-row"}
                onClick={() => setSelectedSubfunction((current) => current?.function_id === item.function_id ? null : item)}
              >
                <span className="omega-subfunction-sequence">{String(item.sequence).padStart(3, "0")}</span>
                <span className="omega-subfunction-name"><strong>{item.name}</strong><small>{item.function_id}</small></span>
                <span className="omega-subfunction-state">{item.status.replaceAll("_", " ")}</span>
              </button>
            ))}
            {!filteredSubfunctions.length && <p className="muted">Žádná podfunkce neodpovídá hledání.</p>}
          </div>
          {selectedSubfunction && <div className="omega-subfunction-detail" aria-live="polite">
            <div className="panel-heading">
              <div><p className="eyebrow">ZÁZNAM PODFUNKCE</p><h4>{selectedSubfunction.name}</h4></div>
              <button type="button" className="secondary" onClick={() => setSelectedSubfunction(null)}>Zavřít</button>
            </div>
            <div className="status-row"><span>Identifikátor</span><strong>{selectedSubfunction.function_id}</strong></div>
            <div className="status-row"><span>Nadřazená funkce</span><strong>{selectedSubfunction.parent_function_id}</strong></div>
            <div className="status-row"><span>Stav registrace</span><strong>{selectedSubfunction.status}</strong></div>
            <p className="muted">Tento záznam potvrzuje evidenci podfunkce v katalogu. Samostatné spuštění se zpřístupní až po ověření její implementace, oprávnění a provozního kontraktu.</p>
          </div>}
        </div>}
      </>}
    </section>
  );
}
