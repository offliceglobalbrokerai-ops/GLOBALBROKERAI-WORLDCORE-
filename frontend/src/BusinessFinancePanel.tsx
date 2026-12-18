import { useCallback, useEffect, useState, type FormEvent } from "react";

type Invoice = {
  invoice_id: string;
  invoice_number: string;
  currency_code: string;
  due_date: string;
  net_minor: number;
  tax_minor: number;
  total_minor: number;
  status: "draft" | "issued" | "void" | string;
  journal_entry_id?: string | null;
  lines: Array<{ description: string; net_minor: number; tax_minor: number }>;
};

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function financeCall<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(baseUrl + path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...init?.headers }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Požadavek selhal (${response.status})`);
  }
  return response.json() as Promise<T>;
}

function money(amount: number, currency: string): string {
  return `${amount.toLocaleString()} minor units ${currency}`;
}

export default function BusinessFinancePanel({ token, organizationId }: { token: string; organizationId: string }) {
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [customerRef, setCustomerRef] = useState("");
  const [currency, setCurrency] = useState("EUR");
  const [dueDate, setDueDate] = useState("");
  const [description, setDescription] = useState("");
  const [netMinor, setNetMinor] = useState("10000");
  const [taxMinor, setTaxMinor] = useState("0");
  const [taxEvidence, setTaxEvidence] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const root = `/organizations/${encodeURIComponent(organizationId)}/finance`;
  const load = useCallback(async () => {
    const result = await financeCall<{ invoices: Invoice[] }>(root + "/invoices", token);
    setInvoices(result.invoices);
  }, [root, token]);

  useEffect(() => {
    let active = true;
    void financeCall<{ invoices: Invoice[] }>(root + "/invoices", token)
      .then(result => { if (active) setInvoices(result.invoices); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Načtení faktur selhalo"); });
    return () => { active = false; };
  }, [root, token]);

  async function createInvoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const net = Number(netMinor);
      const tax = Number(taxMinor);
      if (!Number.isSafeInteger(net) || net <= 0 || !Number.isSafeInteger(tax) || tax < 0) {
        throw new Error("Částky zadejte jako celá čísla v nejmenších měnových jednotkách.");
      }
      await financeCall<Invoice>(root + "/invoices", token, {
        method: "POST",
        body: JSON.stringify({
          invoice_number: invoiceNumber.trim(),
          customer_ref: customerRef.trim() || null,
          currency_code: currency,
          due_date: dueDate,
          lines: [{ description: description.trim(), net_minor: net, tax_minor: tax }]
        })
      });
      setInvoiceNumber(""); setCustomerRef(""); setDescription("");
      setNotice("Návrh faktury byl uložen. Zatím nebyl vystaven ani zaúčtován.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vytvoření faktury selhalo"); }
    finally { setBusy(false); }
  }

  async function issueInvoice(invoice: Invoice) {
    const evidence = (taxEvidence[invoice.invoice_id] ?? "").trim();
    if (!evidence) { setError("Před vystavením doplňte referenci daňové kontroly."); return; }
    setBusy(true); setError(""); setNotice("");
    try {
      await financeCall<Invoice>(root + `/invoices/${encodeURIComponent(invoice.invoice_id)}/issue`, token, {
        method: "POST", body: JSON.stringify({ tax_review_reference: evidence })
      });
      setNotice(`Faktura ${invoice.invoice_number} byla vystavena a zaúčtována.`);
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Vystavení faktury selhalo"); }
    finally { setBusy(false); }
  }

  return (
    <section className="business-finance" aria-label="Finance a fakturace">
      <div className="business-finance-heading">
        <div><p className="business-os-kicker">WORLD BUSINESS OS · FINANCE CORE</p><h3>Faktury a účetní zápisy</h3>
          <p>Částky se ukládají jako celočíselné minor units. Vystavení vytvoří vyvážený účetní zápis. Používají se pouze měny schválené v globálním registru.</p></div>
        <button type="button" onClick={() => void load()} disabled={busy}>Obnovit</button>
      </div>
      {error && <div className="business-os-alert" role="alert">{error}</div>}
      {notice && <div className="business-os-notice" role="status">{notice}</div>}
      <form className="business-finance-form" onSubmit={createInvoice}>
        <h4>Nový návrh faktury</h4>
        <div className="business-finance-grid">
          <label>Číslo faktury<input value={invoiceNumber} onChange={e => setInvoiceNumber(e.target.value)} maxLength={80} required /></label>
          <label>Odkaz na zákazníka<input value={customerRef} onChange={e => setCustomerRef(e.target.value)} maxLength={200} /></label>
          <label>Měna (schválený ISO kód)<input value={currency} onChange={e => setCurrency(e.target.value.toUpperCase())} minLength={3} maxLength={3} required /></label>
          <label>Datum splatnosti<input type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} required /></label>
          <label>Popis položky<input value={description} onChange={e => setDescription(e.target.value)} maxLength={300} required /></label>
          <label>Čistá částka (minor units, celé číslo)<input type="number" min="1" step="1" value={netMinor} onChange={e => setNetMinor(e.target.value)} required /></label>
          <label>Daň (minor units, celé číslo)<input type="number" min="0" step="1" value={taxMinor} onChange={e => setTaxMinor(e.target.value)} required /></label>
        </div>
        <button className="business-os-primary" type="submit" disabled={busy}>{busy ? "Ukládám…" : "Uložit návrh faktury"}</button>
      </form>
      <div className="business-finance-list">
        <h4>Faktury organizace</h4>
        {invoices.length === 0 ? <p className="business-os-empty">Zatím nejsou vytvořené žádné faktury.</p> : invoices.map(invoice => (
          <article className="business-finance-invoice" key={invoice.invoice_id}>
            <div><strong>{invoice.invoice_number}</strong><span>{invoice.status} · splatnost {invoice.due_date}</span>
              <small>{money(invoice.net_minor, invoice.currency_code)} + daň {money(invoice.tax_minor, invoice.currency_code)} = <b>{money(invoice.total_minor, invoice.currency_code)}</b></small>
              {invoice.journal_entry_id && <small>Účetní zápis: {invoice.journal_entry_id}</small>}
            </div>
            {invoice.status === "draft" && <div className="business-finance-issue">
              <label>Reference daňové kontroly<input value={taxEvidence[invoice.invoice_id] ?? ""} onChange={e => setTaxEvidence(current => ({ ...current, [invoice.invoice_id]: e.target.value }))} maxLength={1000} placeholder="Odkaz / ID schváleného podkladu" /></label>
              <button type="button" onClick={() => void issueInvoice(invoice)} disabled={busy}>Vystavit a zaúčtovat</button>
            </div>}
          </article>
        ))}
      </div>
      <p className="business-os-footnote">Tento modul není certifikovaný účetní ani daňový systém. Daňové částky dodává uživatel; reference podkladu není automatickým právním ověřením. Vystavení vyžaduje oprávnění správce organizace.</p>
    </section>
  );
}
