"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { Badge, Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { MonthPicker } from "./Month";
import { consumption, CURRENCIES, fcfa, money, monthName, type Currency, type Expense, type Finance, type Price } from "./types";

const covers = (e: Expense) => e.months === 1 ? monthName(e.month) : `${e.months} mois dès ${monthName(e.month)}`;
const rateOf = (p: Price) => ({ active: p.active, currency: p.currency, fixed: p.fixed, unit_price: p.unit_price, included: p.included });

/** What each provider costs this month: the invoice when it is typed, else an estimate from the real consumption. */
export function Expenses({ finance, onMonth, onChanged }: { finance: Finance; onMonth: (m: string) => void; onChanged: () => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const [usd, setUsd] = useState(String(finance.usd));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const month = (id: string) => finance.services.find((s) => s.id === id)!;
  const groups = [...new Set(finance.prices.map((p) => p.group))], service = finance.prices.find((p) => p.id === open);
  const invoiced = finance.services.reduce((s, x) => s + (x.invoiced ?? 0), 0);

  async function run(fn: () => Promise<unknown>, done: string) {
    if (pending) return;
    setPending(true);
    setError(null);
    try {
      await fn();
      toast(done);
      onChanged();
    } catch (e) {
      setError(messageOf(e));
    }
    setPending(false);
  }
  const saveRates = (change: Record<string, Partial<ReturnType<typeof rateOf>>>, rate = finance.usd) => run(() => api("/api/console/costs", { method: "PUT", json: {
    usd: rate, rates: Object.fromEntries(finance.prices.map((p) => [p.id, { ...rateOf(p), ...change[p.id] }])) } }), "Tarif enregistré");

  return <>
    <MonthPicker finance={finance} onChange={onMonth} />
    <div className="stats">
      <div><Icon name="card" size={20} /><b>{fcfa(finance.total.cost)}</b><span>de dépenses ce mois</span></div>
      <div><Icon name="check" size={20} /><b>{fcfa(invoiced)}</b><span>confirmés par une facture</span></div>
      <div><Icon name="clock" size={20} /><b>{fcfa(finance.total.cost - invoiced)}</b><span>estimés d&apos;après l&apos;utilisation</span></div>
    </div>
    {groups.map((g) => (
      <section key={g} className="panel block" aria-labelledby={`g-${g}`}>
        <h2 id={`g-${g}`}>{g}<span>{fcfa(finance.prices.filter((p) => p.group === g).reduce((s, p) => s + month(p.id).cost, 0))}</span></h2>
        <table className="table ledger">
          <thead><tr><th>Service</th><th>Utilisation</th><th>État</th><th className="r">Coût du mois</th><th><span className="sr">Actions</span></th></tr></thead>
          <tbody>
            {finance.prices.filter((p) => p.group === g).map((p) => {
              const m = month(p.id);
              return (
                <tr key={p.id} onClick={() => setOpen(p.id)}>
                  <td><b>{p.name}</b><div className="small muted">{p.role}</div></td>
                  <td data-l="Utilisation">{p.id === "other" ? "Factures seulement" : consumption(p.drives, m.used)}</td>
                  <td data-l="État">{m.invoiced !== null ? <Badge label="Facture" cls="b-termine" /> : m.missing ? <Badge label="Facture à saisir" cls="b-ouvert" />
                    : p.active && p.id !== "other" ? <Badge label="Estimation" cls="b-envoye" /> : <Badge label={p.active ? "Rien ce mois" : "Non utilisé"} cls="b-brouillon" />}</td>
                  <td data-l="Coût du mois" className="r amount">{fcfa(m.cost)}</td>
                  <td className="r"><button type="button" className="btn quiet small" aria-label={`Ouvrir ${p.name}`} onClick={(e) => { e.stopPropagation(); setOpen(p.id); }}>Ouvrir</button></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    ))}
    <form className="panel usd" onSubmit={(e) => { e.preventDefault(); saveRates({}, Number(usd)); }}>
      <div className="field"><label htmlFor="usd">Prix d&apos;un dollar (FCFA)</label>
        <input className="input" id="usd" type="number" min={100} max={5000} step="any" required value={usd} onChange={(e) => setUsd(e.target.value)} /></div>
      <button className="btn ghost" type="submit" disabled={pending}>Enregistrer</button>
      <p className="hint">Il sert aux estimations en dollars. L&apos;euro est fixe : 655,957 FCFA. Les factures déjà saisies ne changent pas.</p>
      {!open && <ErrorText>{error}</ErrorText>}
    </form>
    <Dialog open={service !== undefined} onClose={() => { setOpen(null); setError(null); }} title={service?.name ?? ""}>
      {service && <ServiceForm key={service.id} price={service} finance={finance} pending={pending} error={error} run={run} saveRates={saveRates} />}
    </Dialog>
  </>;
}

function ServiceForm({ price: p, finance, pending, error, run, saveRates }: { price: Price; finance: Finance; pending: boolean; error: string | null;
  run: (fn: () => Promise<unknown>, done: string) => void; saveRates: (change: Record<string, Partial<ReturnType<typeof rateOf>>>) => void }) {
  const m = finance.services.find((s) => s.id === p.id)!, bills = finance.expenses.filter((e) => e.service === p.id);
  const [bill, setBill] = useState({ amount: "", currency: p.currency as Currency, months: "1", note: "" });
  const [rate, setRate] = useState({ active: p.active, currency: p.currency as Currency, fixed: String(p.fixed), unit_price: String(p.unit_price), included: String(p.included) });
  const [deleting, setDeleting] = useState<string | null>(null);
  const currencies = Object.entries(CURRENCIES).map(([v, l]) => <option key={v} value={v}>{l}</option>);
  return (
    <div className="stack">
      <p>{p.role}. {m.invoiced !== null ? <>Facturé <b>{fcfa(m.invoiced)}</b> pour {monthName(finance.month)}.</>
        : p.id !== "other" && p.active && <>Estimé à <b>{fcfa(m.estimate)}</b> pour {monthName(finance.month)}.</>}</p>
      <form className="pay" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await api("/api/console/expenses", { method: "POST", json: { service: p.id, month: finance.month, months: Number(bill.months), amount: Number(bill.amount), currency: bill.currency, note: bill.note } });
        setBill({ ...bill, amount: "", note: "" });
      }, "Facture enregistrée"); }}>
        <h3>Facture de {monthName(finance.month)}</h3>
        <div className="row2">
          <div className="field"><label htmlFor="ba">Montant payé</label>
            <input className="input" id="ba" type="number" min={0.01} step="any" required value={bill.amount} onChange={(e) => setBill({ ...bill, amount: e.target.value })} /></div>
          <div className="field"><label htmlFor="bc">Monnaie</label>
            <select className="input" id="bc" value={bill.currency} onChange={(e) => setBill({ ...bill, currency: e.target.value as Currency })}>{currencies}</select></div>
          <div className="field"><label htmlFor="bm">Pour combien de temps</label>
            <select className="input" id="bm" value={bill.months} onChange={(e) => setBill({ ...bill, months: e.target.value })}>
              <option value="1">Ce mois</option><option value="3">3 mois</option><option value="6">6 mois</option><option value="12">1 an</option><option value="24">2 ans</option><option value="36">3 ans</option></select></div>
          <div className="field"><label htmlFor="bn">Note (facultatif)</label>
            <input className="input" id="bn" maxLength={200} value={bill.note} onChange={(e) => setBill({ ...bill, note: e.target.value })} /></div>
        </div>
        <button className="btn" type="submit" disabled={pending}>Enregistrer la facture</button>
      </form>
      {bills.length > 0 && <ul className="paid" aria-label="Factures enregistrées">
        {bills.map((e) => (
          <li key={e.id}><div><b>{money(e.amount, e.currency)}</b>{e.currency !== "XOF" && <span className="muted small"> soit {fcfa(e.amount_xof)}</span>}
            <div className="muted small">{covers(e)}{e.note && `, ${e.note}`}</div></div>
            {deleting === e.id
              ? <button type="button" className="btn danger small" disabled={pending} onClick={() => run(() => api(`/api/console/expenses/${e.id}`, { method: "DELETE" }), "Facture supprimée")}>Confirmer</button>
              : <button type="button" className="btn quiet small" onClick={() => setDeleting(e.id)}>Supprimer</button>}</li>
        ))}</ul>}
      <ErrorText>{error}</ErrorText>
      {p.id !== "other" && <details className="settings"><summary>Tarif utilisé pour l&apos;estimation</summary>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); saveRates({ [p.id]: { active: rate.active, currency: rate.currency, fixed: Number(rate.fixed), unit_price: Number(rate.unit_price), included: Number(rate.included) } }); }}>
          <p className="hint">{p.checked ? "Prix public relevé le 31 décembre 2026" : "Prix de départ, pas encore vérifié"} : {p.source}.</p>
          <label className="switch"><input type="checkbox" role="switch" checked={rate.active} onChange={(e) => setRate({ ...rate, active: e.target.checked })} />
            <span><b>J&apos;utilise ce service</b><span className="hint">Sinon, il n&apos;est pas compté.</span></span></label>
          <div className="row2">
            <div className="field"><label htmlFor="rf">Montant fixe par mois</label>
              <input className="input" id="rf" type="number" min={0} step="any" required value={rate.fixed} onChange={(e) => setRate({ ...rate, fixed: e.target.value })} /></div>
            <div className="field"><label htmlFor="rc">Monnaie du tarif</label>
              <select className="input" id="rc" value={rate.currency} onChange={(e) => setRate({ ...rate, currency: e.target.value as Currency })}>{currencies}</select></div>
            {p.drives && <>
              <div className="field"><label htmlFor="ru">Prix par {p.unit.replace("1 000 emails", "millier d'emails")}</label>
                <input className="input" id="ru" type="number" min={0} step="any" required value={rate.unit_price} onChange={(e) => setRate({ ...rate, unit_price: e.target.value })} /></div>
              <div className="field"><label htmlFor="ri">Déjà compris ({p.drives === "storage" ? "Go" : p.drives === "email" ? "emails" : "messages"})</label>
                <input className="input" id="ri" type="number" min={0} step="any" required value={rate.included} onChange={(e) => setRate({ ...rate, included: e.target.value })} /></div>
            </>}
          </div>
          <button className="btn ghost" type="submit" disabled={pending}>Enregistrer le tarif</button>
        </form></details>}
    </div>
  );
}
