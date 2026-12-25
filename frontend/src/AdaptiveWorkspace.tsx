import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import "./AdaptiveWorkspace.css";

type Device = "phone" | "tablet" | "desktop";
type Settings = { split: number; side: "left" | "right"; panelOpen: boolean; compact: boolean; accent: string };
const defaults: Record<Device, Settings> = {
  phone: { split: 100, side: "right", panelOpen: false, compact: true, accent: "#1766a8" },
  tablet: { split: 72, side: "right", panelOpen: true, compact: false, accent: "#1766a8" },
  desktop: { split: 78, side: "right", panelOpen: true, compact: false, accent: "#1766a8" }
};
const storageKey = "globalbrokerai.omega.personal-layout.v1";

function detectDevice(): Device {
  if (typeof window === "undefined") return "desktop";
  const width = window.innerWidth;
  const touch = navigator.maxTouchPoints > 0;
  if (width <= 680) return "phone";
  if (width <= 1100 || (touch && width <= 1366)) return "tablet";
  return "desktop";
}
function readSettings(): Partial<Record<Device, Settings>> {
  try {
    const raw = localStorage.getItem(storageKey);
    return raw ? JSON.parse(raw) as Partial<Record<Device, Settings>> : {};
  } catch { return {}; }
}

export default function AdaptiveWorkspace({ children }: { children: ReactNode }) {
  const [device, setDevice] = useState<Device>(detectDevice);
  const [saved, setSaved] = useState<Partial<Record<Device, Settings>>>(readSettings);
  const [settings, setSettings] = useState<Settings>(() => ({ ...defaults[detectDevice()], ...readSettings()[detectDevice()] }));
  const [dragging, setDragging] = useState(false);
  const layoutRef = useRef<HTMLDivElement>(null);
  const current = useMemo(() => ({ ...defaults[device], ...saved[device], ...settings }), [device, saved, settings]);

  useEffect(() => {
    const update = () => {
      const next = detectDevice();
      setDevice(next);
      setSettings({ ...defaults[next], ...readSettings()[next] });
    };
    window.addEventListener("resize", update);
    window.addEventListener("orientationchange", update);
    return () => { window.removeEventListener("resize", update); window.removeEventListener("orientationchange", update); };
  }, []);

  useEffect(() => {
    if (!dragging) return;
    const move = (event: globalThis.PointerEvent) => {
      const bounds = layoutRef.current?.getBoundingClientRect();
      if (!bounds) return;
      const ratio = device === "phone"
        ? ((event.clientY - bounds.top) / bounds.height) * 100
        : ((event.clientX - bounds.left) / bounds.width) * 100;
      setSettings((value) => ({ ...value, split: Math.max(25, Math.min(85, ratio)) }));
    };
    const stop = () => setDragging(false);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
    };
  }, [dragging, device]);

  function save() {
    const next = { ...saved, [device]: current };
    localStorage.setItem(storageKey, JSON.stringify(next));
    setSaved(next);
  }
  function reset() {
    setSettings(defaults[device]);
    const next = { ...saved, [device]: defaults[device] };
    localStorage.setItem(storageKey, JSON.stringify(next));
    setSaved(next);
  }
  function startDrag(event: PointerEvent<HTMLButtonElement>) {
    event.preventDefault();
    setDragging(true);
  }

  const vertical = device === "phone";
  const mainSize = current.panelOpen ? current.split : 100;
  const sideSize = 100 - mainSize;
  return (
    <div className={`omega-adaptive omega-${device} ${current.compact ? "omega-compact" : ""} ${vertical ? "omega-stacked" : ""} ${dragging ? "omega-dragging" : ""}`} ref={layoutRef} style={{ "--omega-accent": current.accent } as CSSProperties}>
      <section className="omega-main-pane" style={vertical ? { height: `calc(${mainSize}% - 7px)` } : { width: `calc(${mainSize}% - 7px)` }}>
        {children}
      </section>
      {current.panelOpen && (
        <>
          <button
            className={`omega-splitter ${vertical ? "omega-splitter-horizontal" : "omega-splitter-vertical"}`}
            type="button" aria-label="Přetáhnout předěl pracovních ploch"
            title="Přetáhněte pro změnu velikosti panelů"
            onPointerDown={startDrag}
          ><span /></button>
          <aside className="omega-settings-pane" style={vertical ? { height: `calc(${sideSize}% - 7px)` } : { width: `calc(${sideSize}% - 7px)` }}>
            <div className="omega-settings-header">
              <div><small>OMEGA ADAPTIVE INTERFACE</small><h2>Moje nastavení</h2></div>
              <button type="button" className="omega-icon-button" aria-label="Zavřít nastavení" onClick={() => setSettings((v) => ({ ...v, panelOpen: false }))}>×</button>
            </div>
            <div className="omega-device-pill">Rozpoznané zařízení: <strong>{device === "phone" ? "Telefon" : device === "tablet" ? "Tablet" : "Počítač"}</strong></div>
            <section className="omega-setting-group">
              <h3>Rozdělení obrazovky</h3>
              <label className="omega-field-label" htmlFor="omega-split">Velikost hlavní plochy <strong>{Math.round(current.split)} %</strong></label>
              <input id="omega-split" type="range" min="25" max="85" value={current.split} onChange={(e) => setSettings((v) => ({ ...v, split: Number(e.target.value) }))} />
              <div className="omega-setting-actions"><button type="button" onClick={() => setSettings((v) => ({ ...v, split: 50 }))}>50 / 50</button><button type="button" onClick={() => setSettings((v) => ({ ...v, split: 70 }))}>70 / 30</button><button type="button" onClick={() => setSettings((v) => ({ ...v, split: 80 }))}>80 / 20</button></div>
            </section>
            <section className="omega-setting-group">
              <h3>Postranní panel</h3>
              <div className="omega-setting-actions"><button type="button" className={current.side === "left" ? "active" : ""} onClick={() => setSettings((v) => ({ ...v, side: "left" }))}>Vlevo</button><button type="button" className={current.side === "right" ? "active" : ""} onClick={() => setSettings((v) => ({ ...v, side: "right" }))}>Vpravo</button></div>
              <label className="omega-check"><input type="checkbox" checked={current.panelOpen} onChange={(e) => setSettings((v) => ({ ...v, panelOpen: e.target.checked }))}/> Zobrazit panel nastavení</label>
            </section>
            <section className="omega-setting-group">
              <h3>Vzhled</h3>
              <label className="omega-check"><input type="checkbox" checked={current.compact} onChange={(e) => setSettings((v) => ({ ...v, compact: e.target.checked }))}/> Kompaktní rozložení</label>
              <label className="omega-field-label" htmlFor="omega-accent">Barva zvýraznění</label>
              <input id="omega-accent" className="omega-color" type="color" value={current.accent} onChange={(e) => setSettings((v) => ({ ...v, accent: e.target.value }))}/>
            </section>
            <section className="omega-setting-group">
              <h3>Uložení</h3>
              <p>Nastavení se ukládá v tomto prohlížeči samostatně pro telefon, tablet a počítač.</p>
              <button type="button" className="omega-save-button" onClick={save}>Uložit moje rozložení</button>
              <button type="button" className="omega-reset-button" onClick={reset}>Obnovit výchozí nastavení</button>
            </section>
            <p className="omega-local-note">OMEGA · lokální nastavení zařízení</p>
          </aside>
        </>
      )}
      {!current.panelOpen && <button className="omega-open-settings" type="button" onClick={() => setSettings((v) => ({ ...v, panelOpen: true }))}>⚙ Nastavení stránky</button>}
      {current.panelOpen && current.side === "left" && <style>{".omega-settings-pane{order:-1}.omega-splitter{order:0}.omega-main-pane{order:1}"}</style>}
    </div>
  );
}
