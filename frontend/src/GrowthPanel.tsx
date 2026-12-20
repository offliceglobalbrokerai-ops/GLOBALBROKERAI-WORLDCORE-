import { useState } from "react";

/** Offline acquisition planning. Estimates are not sales forecasts. */
export default function GrowthPanel() {
  const [country, setCountry] = useState("CZ");
  const [target, setTarget] = useState("50");
  const [conversion, setConversion] = useState("5");
  const countryValid = /^[A-Z]{2}$/.test(country);
  const targetNumber = Number(target);
  const rateNumber = Number(conversion);
  const valid = countryValid && target.trim() !== "" && conversion.trim() !== "" && Number.isInteger(targetNumber) && targetNumber >= 1 && targetNumber <= 1000000 && Number.isFinite(rateNumber) && rateNumber > 0 && rateNumber <= 100;
  const leads = valid ? Math.ceil(targetNumber / (rateNumber / 100)) : null;
  return <section className="panel" aria-labelledby="growth-title">
    <div className="panel-heading"><div><p className="eyebrow">GLOBAL CUSTOMER ENGINE / OFFLINE PLAN</p><h2 id="growth-title">Country launch target</h2></div><span className="tag">NO TRACKING</span></div>
    <p className="muted">Plan qualified leads needed for paying customers. This does not acquire customers, send messages or charge anyone.</p>
    <div className="field-row">
      <div><label htmlFor="growth-country">Country code (ISO alpha-2)</label><input id="growth-country" value={country} maxLength={2} onChange={e => setCountry(e.target.value.toUpperCase())} /></div>
      <div><label htmlFor="growth-target">Target paying customers</label><input id="growth-target" type="number" min="1" max="1000000" step="1" value={target} onChange={e => setTarget(e.target.value)} /></div>
      <div><label htmlFor="growth-conversion">Assumed qualified-lead conversion (%)</label><input id="growth-conversion" type="number" min="0.01" max="100" step="0.1" value={conversion} onChange={e => setConversion(e.target.value)} /></div>
    </div>
    <p role="status" aria-live="polite">{leads === null ? "Enter a valid country code, target and conversion rate." : `${leads.toLocaleString()} qualified leads needed in ${country} (scenario only).`}</p>
    <p className="hint">A country code is not proof of legal, tax or payment eligibility. Verify product readiness before launch.</p>
  </section>;
}
