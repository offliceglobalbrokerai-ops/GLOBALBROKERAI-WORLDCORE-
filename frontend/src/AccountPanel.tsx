import { useState, type FormEvent } from "react";
import { api, type AccountUser } from "./api";

type Props = {
  account: AccountUser | null;
  onAccountChange: (account: AccountUser | null) => void;
  onClose: () => void;
};

export default function AccountPanel({ account, onAccountChange, onClose }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (mode === "register") {
        await api.registerAccount({ email: email.trim(), display_name: displayName.trim(), password });
      }
      const result = await api.loginAccount({ email: email.trim(), password });
      onAccountChange(result.user);
      setMessage(mode === "register" ? "Účet byl vytvořen a přihlášení proběhlo." : "Přihlášení proběhlo.");
      setPassword("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Operaci účtu se nepodařilo dokončit.");
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setError("");
    try {
      await api.logoutAccount();
      onAccountChange(null);
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Odhlášení se nepodařilo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="account-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <section className="account-dialog" role="dialog" aria-modal="true" aria-labelledby="account-title">
        <button className="account-close" type="button" onClick={onClose} aria-label="Zavřít">×</button>
        <p className="landing-eyebrow">GLOBALBROKERAI / ÚČET</p>
        <h2 id="account-title">{account ? "Váš účet" : mode === "login" ? "Přihlášení" : "Vytvořit účet"}</h2>
        {account ? (
          <div className="account-profile">
            <div className="account-avatar">{account.display_name.slice(0, 1).toUpperCase()}</div>
            <strong>{account.display_name}</strong>
            <span>{account.email}</span>
            <span className="account-state">{account.email_verified ? "E-mail ověřen" : "E-mail zatím není ověřen"}</span>
            <button className="landing-primary account-submit" type="button" onClick={() => void logout()} disabled={busy}>{busy ? "Odhlašuji…" : "Odhlásit se"}</button>
          </div>
        ) : (
          <>
            <p className="account-intro">Účet propojí vaše nastavení a osobní pracovní prostor. Heslo se odesílá pouze zabezpečenému API.</p>
            <div className="account-modes">
              <button type="button" className={mode === "login" ? "active" : ""} onClick={() => { setMode("login"); setError(""); }}>Přihlásit</button>
              <button type="button" className={mode === "register" ? "active" : ""} onClick={() => { setMode("register"); setError(""); }}>Vytvořit účet</button>
            </div>
            <form className="account-form" onSubmit={(event) => void submit(event)}>
              {mode === "register" && <label>Jméno a příjmení<input value={displayName} onChange={(event) => setDisplayName(event.target.value)} autoComplete="name" minLength={1} maxLength={120} required /></label>}
              <label>E-mail<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" maxLength={254} required /></label>
              <label>Heslo<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "register" ? 12 : 1} maxLength={1024} required /></label>
              {mode === "register" && <p className="account-hint">Heslo musí mít alespoň 12 znaků.</p>}
              {error && <p className="account-error" role="alert">{error}</p>}
              {message && <p className="account-success" role="status">{message}</p>}
              <button className="landing-primary account-submit" type="submit" disabled={busy}>{busy ? "Zpracovávám…" : mode === "login" ? "Přihlásit se" : "Vytvořit účet a přihlásit"}</button>
            </form>
            <p className="account-security">Přihlášení používá HttpOnly session cookie. Přístupový token není ukládán do localStorage ani sessionStorage.</p>
          </>
        )}
        {error && account && <p className="account-error" role="alert">{error}</p>}
      </section>
    </div>
  );
}
