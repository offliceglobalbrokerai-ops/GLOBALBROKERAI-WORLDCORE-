import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api,
  setSessionToken,
  type Account,
  type PersonalIntegration,
  type PersonalPlan,
} from "./api";

export default function PersonalAssistantPanel() {
  const [account, setAccount] = useState<Account | null>(null);
  const [integrations, setIntegrations] = useState<PersonalIntegration[]>([]);
  const [selectedProvider, setSelectedProvider] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>([]);
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [requestText, setRequestText] = useState("");
  const [plan, setPlan] = useState<PersonalPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const selected = useMemo(
    () => integrations.find((item) => item.provider_id === selectedProvider) ?? null,
    [integrations, selectedProvider],
  );

  async function loadIntegrations() {
    const response = await api.personalIntegrations();
    setIntegrations(response.integrations);
    setSelectedProvider((current) =>
      current && response.integrations.some((item) => item.provider_id === current)
        ? current
        : response.integrations[0]?.provider_id ?? "",
    );
  }

  useEffect(() => {
    let active = true;
    api.currentAccount()
      .then(async (current) => {
        if (!active) return;
        setAccount(current);
        const response = await api.personalIntegrations();
        if (active) {
          setIntegrations(response.integrations);
          setSelectedProvider(response.integrations[0]?.provider_id ?? "");
        }
      })
      .catch(() => {
        if (active) setAccount(null);
      });
    return () => { active = false; };
  }, []);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (authMode === "register") {
        await api.register({ email: email.trim(), display_name: displayName.trim(), password });
      }
      const result = await api.login({ email: email.trim(), password });
      setSessionToken(result.access_token);
      setAccount(result.user);
      setPassword("");
      await loadIntegrations();
      setNotice("Účet je přihlášen. Oprávnění integrací zůstávají pod kontrolou uživatele.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Přihlášení se nezdařilo.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    try {
      await api.logout();
    } catch {
      // The local session is cleared even if the server session already expired.
    } finally {
      setSessionToken(null);
      setAccount(null);
      setIntegrations([]);
      setPlan(null);
      setBusy(false);
    }
  }

  async function grantConsent() {
    if (!selected || !selectedScopes.length || !consentConfirmed) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api.grantPersonalConsent(selected.provider_id, selectedScopes);
      setNotice(result.notice);
      setConsentConfirmed(false);
      setSelectedScopes([]);
      await loadIntegrations();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Oprávnění se nepodařilo uložit.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeConsent() {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      await api.revokePersonalConsent(selected.provider_id);
      setNotice("Uložená oprávnění této integrace byla odebrána.");
      await loadIntegrations();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Oprávnění se nepodařilo odebrat.");
    } finally {
      setBusy(false);
    }
  }

  async function createPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!requestText.trim()) return;
    setBusy(true);
    setError("");
    setPlan(null);
    try {
      setPlan(await api.planPersonalRequest(requestText.trim()));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Požadavek se nepodařilo analyzovat.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel personal-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">AI PERSONAL X</p><h2>Osobní asistent a integrace</h2></div>
        <span className="tag">CONSENT CONTROL</span>
      </div>
      <p className="muted">
        Přihlášený účet vlastní svá oprávnění. Asistent nejprve připraví plán;
        externí akce ani připojení poskytovatele se tím automaticky nespouští.
      </p>

      {!account ? (
        <form className="personal-auth" onSubmit={authenticate}>
          <div className="field-row">
            <div>
              <label htmlFor="personal-auth-mode">Účet</label>
              <select
                id="personal-auth-mode"
                value={authMode}
                onChange={(event) => setAuthMode(event.target.value as "login" | "register")}
              >
                <option value="login">Přihlásit</option>
                <option value="register">Vytvořit účet</option>
              </select>
            </div>
            {authMode === "register" && <div>
              <label htmlFor="personal-display-name">Zobrazované jméno</label>
              <input id="personal-display-name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} required maxLength={120} />
            </div>}
          </div>
          <div className="field-row">
            <div>
              <label htmlFor="personal-email">E-mail</label>
              <input id="personal-email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required maxLength={254} />
            </div>
            <div>
              <label htmlFor="personal-password">Heslo</label>
              <input id="personal-password" type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} required minLength={12} maxLength={1024} />
            </div>
          </div>
          <button className="primary" type="submit" disabled={busy}>
            {busy ? "Probíhá..." : authMode === "login" ? "Přihlásit k účtu" : "Vytvořit účet a přihlásit"}
          </button>
        </form>
      ) : (
        <>
          <div className="personal-account-row">
            <div><strong>{account.display_name}</strong><span>{account.email}</span></div>
            <button className="secondary" type="button" onClick={() => void signOut()} disabled={busy}>Odhlásit</button>
          </div>

          <div className="personal-grid">
            <div className="personal-subpanel">
              <div className="subheading">Připojení a oprávnění</div>
              <label htmlFor="personal-provider">Poskytovatel</label>
              <select id="personal-provider" value={selectedProvider} onChange={(event) => { setSelectedProvider(event.target.value); setSelectedScopes([]); setConsentConfirmed(false); }}>
                {integrations.map((item) => <option key={item.provider_id} value={item.provider_id}>{item.display_name} · {item.category}</option>)}
              </select>
              {selected && <>
                <p className="personal-access-note">{selected.access_note}</p>
                <div className="personal-status-row">
                  <span>Stav</span>
                  <strong>{selected.connection_status === "consented_not_connected" ? "Oprávnění udělena · účet nepřipojen" : "Nepřipojeno"}</strong>
                </div>
                <div className="personal-scopes">
                  {selected.capabilities.map((scope) => (
                    <label className="personal-scope" key={scope}>
                      <input
                        type="checkbox"
                        checked={selectedScopes.includes(scope)}
                        onChange={(event) => setSelectedScopes((current) =>
                          event.target.checked
                            ? [...current, scope]
                            : current.filter((item) => item !== scope)
                        )}
                      />
                      <span>{scope}</span>
                      {selected.granted_scopes.includes(scope) && <small>ULOŽENO</small>}
                    </label>
                  ))}
                </div>
                <label className="personal-consent">
                  <input type="checkbox" checked={consentConfirmed} onChange={(event) => setConsentConfirmed(event.target.checked)} />
                  <span>Souhlasím s uložením vybraných oprávnění pro tento účet.</span>
                </label>
                <div className="personal-actions">
                  <button className="primary" type="button" onClick={() => void grantConsent()} disabled={busy || !selectedScopes.length || !consentConfirmed}>Uložit oprávnění</button>
                  <button className="secondary" type="button" onClick={() => void revokeConsent()} disabled={busy || !selected.granted_scopes.length}>Odebrat vše</button>
                </div>
              </>}
              <p className="hint">Uložení souhlasu není OAuth připojení. Živý přístup vyžaduje samostatný schválený konektor.</p>
            </div>

            <div className="personal-subpanel">
              <div className="subheading">Příkaz osobnímu asistentovi</div>
              <form onSubmit={createPlan}>
                <label htmlFor="personal-request">Co má asistent připravit?</label>
                <textarea id="personal-request" rows={4} maxLength={4000} value={requestText} onChange={(event) => setRequestText(event.target.value)} placeholder="Například: kalendář, přečti PDF, naplánuj cestu..." required />
                <button className="primary" type="submit" disabled={busy || !requestText.trim()}>{busy ? "Analyzuji..." : "Připravit plán"}</button>
              </form>
              {plan && <div className="personal-plan" aria-live="polite">
                <div className="personal-status-row"><strong>{plan.status.replaceAll("_", " ").toUpperCase()}</strong><span>{plan.plan.risk}</span></div>
                <p>{plan.message}</p>
                <dl>
                  <div><dt>Akce</dt><dd>{plan.plan.intent}</dd></div>
                  <div><dt>Integrace</dt><dd>{plan.plan.provider_id ?? "Bez externí integrace"}</dd></div>
                  <div><dt>Oprávnění</dt><dd>{plan.plan.capability ?? "Není vyžadováno / není určeno"}</dd></div>
                  <div><dt>Rozhodnutí</dt><dd>{plan.decision.reason}</dd></div>
                </dl>
                <small>Režim: pouze plánování. Žádná externí akce nebyla provedena.</small>
              </div>}
            </div>
          </div>
        </>
      )}

      {error && <div className="alert" role="alert">{error}</div>}
      {notice && <p className="personal-notice" role="status">{notice}</p>}
    </section>
  );
}
