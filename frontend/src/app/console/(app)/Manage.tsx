"use client";

import { useState } from "react";
import { Badge, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { PLANS } from "./TenantForm";
import { ago, BILLING, billingNote, fcfa, METHODS, today, type Payment, type Row } from "./types";

/** One client: who to call, what they paid, and the settings of their space. */
export function Manage({ row, payments, confirmSuspend, setConfirmSuspend, onChanged }:
  { row: Row; payments: Payment[]; confirmSuspend: boolean; setConfirmSuspend: (v: boolean) => void; onChanged: () => void }) {
  const [plan, setPlan] = useState<string>(row.plan);
  const [years, setYears] = useState(String(row.retention_years));
  const [price, setPrice] = useState(String(row.monthly_price ?? ""));
  const [pay, setPay] = useState({ amount: row.price ? String(row.price) : "", months: "1", method: "mobile_money", reference: "", paid_on: today() });
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);

  const byMonths = (months: string) => setPay({ ...pay, months, amount: row.price ? String(row.price * Number(months)) : pay.amount });

  async function run(fn: () => Promise<unknown>, done: string) {
    if (pending) return;
    setPending(true);
    setError(null);
    try { await fn(); toast(done); onChanged(); } catch (e) { setError(messageOf(e)); }
    setPending(false);
  }
  const patch = (json: object, done: string) => run(() => api(`/api/console/tenants/${row.id}`, { method: "PATCH", json }), done);

  if (confirmSuspend) return (
    <div className="stack">
      <p>Ses utilisateurs et signataires n&apos;auront plus accès. Les documents restent conservés et vous pourrez réactiver l&apos;espace.</p>
      <ErrorText>{error}</ErrorText>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button type="button" className="btn ghost" onClick={() => setConfirmSuspend(false)}>Garder actif</button>
        <button type="button" className="btn danger" disabled={pending}
          onClick={() => patch({ status: "suspended" }, "Espace suspendu").then(() => setConfirmSuspend(false))}>Suspendre l&apos;espace</button>
      </div>
    </div>
  );

  return (
    <div className="stack manage">
      <div className="who">
        <Badge {...BILLING[row.billing]} /><span className="muted small">{billingNote(row)}</span>
        <p className="small">
          {row.contact_email && <a href={`mailto:${row.contact_email}`}>{row.contact_email}</a>}
          {row.contact_phone && <a href={`tel:${row.contact_phone.replace(/[^+\d]/g, "")}`}>{row.contact_phone}</a>}
        </p>
        <p className="muted small">Client depuis le {formatDate(row.created_at)}{row.from_site && ", inscrit depuis le site"}. Dernière activité : {ago(row.last_activity).toLowerCase()}.</p>
      </div>
      <form className="pay" onSubmit={(e) => { e.preventDefault();
        run(() => api(`/api/console/tenants/${row.id}/payments`, { method: "POST", json: { ...pay, amount: Number(pay.amount), months: Number(pay.months) } }), "Paiement enregistré"); }}>
        <h3>Enregistrer un paiement</h3>
        <div className="row2">
          <div className="field"><label htmlFor="pm">Durée payée</label>
            <select className="input" id="pm" value={pay.months} onChange={(e) => byMonths(e.target.value)}>
              {[1, 2, 3, 6, 12].map((n) => <option key={n} value={n}>{n} mois</option>)}</select></div>
          <div className="field"><label htmlFor="pa">Montant reçu (FCFA)</label>
            <input className="input" id="pa" type="number" min={1} step={1} required value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} /></div>
          <div className="field"><label htmlFor="pw">Moyen de paiement</label>
            <select className="input" id="pw" value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>
              {Object.entries(METHODS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
          <div className="field"><label htmlFor="pd">Reçu le</label>
            <input className="input" id="pd" type="date" required max={today()} value={pay.paid_on} onChange={(e) => setPay({ ...pay, paid_on: e.target.value })} /></div>
        </div>
        <div className="field"><label htmlFor="pr">Référence (facultatif)</label>
          <input className="input" id="pr" maxLength={200} value={pay.reference} placeholder="Numéro de transaction, de reçu…" onChange={(e) => setPay({ ...pay, reference: e.target.value })} /></div>
        <button className="btn" type="submit" disabled={pending}>Enregistrer le paiement</button>
      </form>
      {payments.length > 0 && (
        <ul className="paid" aria-label="Paiements reçus">
          {payments.map((p) => (
            <li key={p.id}><div><b>{fcfa(p.amount)}</b> <span className="muted small">{METHODS[p.method]}, le {formatDate(p.paid_on)}</span>
              <div className="muted small">Du {formatDate(p.covers_from)} au {formatDate(p.covers_until)}{p.reference && `, ${p.reference}`}</div></div>
              {/* the last one only, like the server: the following ones were counted from its end */}
              {payments.every((o) => o.covers_until <= p.covers_until) && (deleting === p.id
                ? <button type="button" className="btn danger small" disabled={pending} onClick={() => run(() => api(`/api/console/payments/${p.id}`, { method: "DELETE" }), "Paiement supprimé")}>Confirmer</button>
                : <button type="button" className="btn quiet small" onClick={() => setDeleting(p.id)}>Supprimer</button>)}
            </li>
          ))}
        </ul>
      )}
      <ErrorText>{error}</ErrorText>
      <details className="settings"><summary>Offre et réglages</summary><div className="stack">
      <label className="switch"><input type="checkbox" role="switch" checked={row.free} disabled={pending} onChange={(e) => patch({ free: e.target.checked }, e.target.checked ? "Client gratuit" : "Client payant")} />
        <span><b>Client gratuit</b><span className="hint">Garde toutes les fonctions de son offre, sans rien devoir.</span></span></label>
      <section className="row" style={{ alignItems: "end" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="mprice">Prix convenu par mois (FCFA)</label>
          <input className="input" id="mprice" type="number" min={0} value={price} placeholder={row.plan === "enterprise" ? "À fixer" : "Celui de l'offre"} onChange={(e) => setPrice(e.target.value)} /></div>
        <button type="button" className="btn ghost" disabled={pending} onClick={() => patch({ monthly_price: Number(price) || 0 }, "Prix enregistré")}>Enregistrer le prix</button>
      </section>
      <section className="row" style={{ alignItems: "end" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="mplan">Offre</label>
          <select className="input" id="mplan" value={plan} onChange={(e) => setPlan(e.target.value)}>
            {Object.entries(PLANS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></div>
        <button type="button" className="btn ghost" disabled={pending || plan === row.plan} onClick={() => patch({ plan }, "Offre modifiée")}>Changer d&apos;offre</button>
      </section>
      <section className="row" style={{ alignItems: "end" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="myears">Durée de conservation (années)</label>
          <input className="input" id="myears" type="number" min={10} max={50} value={years} onChange={(e) => setYears(e.target.value)} /></div>
        <button type="button" className="btn ghost" disabled={pending} onClick={() => {
          const n = Number(years);
          if (!Number.isInteger(n) || n < 10 || n > 50) return setError("Entre 10 et 50 ans (10 ans minimum pour les actes de commerce).");
          patch({ retention_years: n }, "Durée de conservation enregistrée");
        }}>Enregistrer la durée</button>
      </section>
      <section className="row" style={{ alignItems: "end" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="memail">Nouvel email (facultatif)</label>
          <input className="input" id="memail" type="email" maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Si l'adresse était erronée" /></div>
        <button type="button" className="btn ghost" disabled={pending} onClick={() => run(async () => {
          const r = await api<{ email: string }>(`/api/console/tenants/${row.id}/resend-invite`, { method: "POST", json: email.trim() ? { email: email.trim() } : {} });
          toast(`Invitation renvoyée à ${r?.email ?? email.trim()}`);
        }, "Invitation renvoyée")}>Renvoyer l&apos;invitation</button>
      </section>
      </div></details>
      <div className="row" style={{ justifyContent: "flex-end", borderTop: "1px solid var(--trait)", paddingTop: 14 }}>
        {row.status === "suspended"
          ? <button type="button" className="btn" disabled={pending} onClick={() => patch({ status: "active" }, "Espace réactivé")}>Réactiver</button>
          : <button type="button" className="btn ghost danger" onClick={() => setConfirmSuspend(true)}>Suspendre</button>}
      </div>
    </div>
  );
}
