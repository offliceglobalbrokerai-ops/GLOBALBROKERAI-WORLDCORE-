import { useState } from "react";
import { createPortal } from "react-dom";
import "./MobileNavigation.css";

const destinations = [
  { label: "Přehled", target: ".intro", symbol: "⌂" },
  { label: "AI", target: ".task-panel", symbol: "✳" },
  { label: "Moduly", target: ".unified-tree-panel", symbol: "▦" },
  { label: "PICO", target: ".pico-panel", symbol: "◈" },
  { label: "Systém", target: ".lower-grid", symbol: "⚙" },
];

export default function MobileNavigation() {
  const [active, setActive] = useState("Přehled");
  const [menuOpen, setMenuOpen] = useState(false);

  function navigate(label: string, target: string) {
    const element = document.querySelector<HTMLElement>(target);
    if (!element) return;
    setActive(label);
    setMenuOpen(false);
    element.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const root = document.getElementById("mobile-navigation-root");
  if (!root) return null;

  return createPortal(
    <>
      <button
        className="mobile-menu-toggle"
        type="button"
        aria-label={menuOpen ? "Zavřít navigaci" : "Otevřít navigaci"}
        aria-expanded={menuOpen}
        onClick={() => setMenuOpen((value) => !value)}
      >
        <span>{menuOpen ? "×" : "☰"}</span>
        <span>{menuOpen ? "Zavřít" : "Navigace"}</span>
      </button>
      {menuOpen && (
        <div className="mobile-menu-backdrop" onClick={() => setMenuOpen(false)}>
          <nav className="mobile-menu-sheet" aria-label="Hlavní navigace" onClick={(event) => event.stopPropagation()}>
            <div className="mobile-menu-heading">
              <strong>WORLD CORE X</strong>
              <span>Rychlý přístup k modulům</span>
            </div>
            {destinations.map((item) => (
              <button key={item.label} type="button" onClick={() => navigate(item.label, item.target)}>
                <span className="mobile-nav-symbol">{item.symbol}</span>
                <span>{item.label}</span>
                <span className="mobile-nav-arrow">›</span>
              </button>
            ))}
          </nav>
        </div>
      )}
      <nav className="mobile-bottom-nav" aria-label="Mobilní navigace">
        {destinations.map((item) => (
          <button
            key={item.label}
            type="button"
            className={active === item.label ? "active" : ""}
            aria-current={active === item.label ? "page" : undefined}
            onClick={() => navigate(item.label, item.target)}
          >
            <span className="mobile-nav-symbol">{item.symbol}</span>
            <span>{item.label}</span>
          </button>
        ))}
      </nav>
    </>,
    root
  );
}
