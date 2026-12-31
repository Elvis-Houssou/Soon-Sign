"use client";

import { useState } from "react";
import { PLANS } from "./TenantForm";
import { fcfa, simulate, type Price } from "./types";

type Plan = keyof typeof PLANS;
// Clients at the very limit of their plan: the most careful case.
const START = {
  starter: { clients: "5", documents: "50", gb: "5", price: "25000" }, business: { clients: "2", documents: "500", gb: "50", price: "75000" },
  enterprise: { clients: "0", documents: "1000", gb: "100", price: "200000" } };
const n = (v: string) => Math.max(0, Number(v) || 0);

export function Simulator({ prices }: { prices: Price[] }) {
  const [mix, setMix] = useState<Record<Plan, Record<"clients" | "documents" | "gb" | "price", string>>>(START);
  const [emails, setEmails] = useState("5");
  const [codes, setCodes] = useState("50");
  const line = (p: Plan) => ({ clients: n(mix[p].clients), documents: n(mix[p].documents), gb: n(mix[p].gb), price: n(mix[p].price) });
  const r = simulate(prices, { starter: line("starter"), business: line("business"), enterprise: line("enterprise") }, n(emails), n(codes));
  const input = (p: Plan, k: "clients" | "documents" | "gb" | "price", label: string) => (
    <td data-l={label}><input className="input" type="number" min={0} aria-label={`${label}, ${PLANS[p]}`} value={mix[p][k]}
      onChange={(e) => setMix({ ...mix, [p]: { ...mix[p], [k]: e.target.value } })} /></td>);
  return (
    <section className="panel block sim" aria-labelledby="sim"><h2 id="sim">Simulateur</h2>
      <p className="muted inset">Changez les chiffres pour voir si vous gagnez de l&apos;argent. Au départ, chaque client utilise son offre au maximum : c&apos;est le cas le plus prudent.</p>
      <table className="table ledger flat">
        <thead><tr><th>Offre</th><th>Clients</th><th>Documents</th><th>Go</th><th>Prix</th><th className="r">Coûte</th><th className="r">Laisse</th></tr></thead>
        <tbody>{r.lines.map((l) => (
          <tr key={l.plan}><td><b>{PLANS[l.plan]}</b><div className="small muted">{l.needed === null ? "Prix trop bas" : `${l.needed} client${l.needed > 1 ? "s" : ""} pour couvrir les frais fixes`}</div></td>
            {input(l.plan, "clients", "Clients")}{input(l.plan, "documents", "Documents par mois")}{input(l.plan, "gb", "Go gardés")}{input(l.plan, "price", "Prix par mois")}
            <td data-l="Coûte par client" className="r amount">{fcfa(l.each)}</td><td data-l="Laisse par client" className={`r amount ${l.gain < 0 ? "neg" : ""}`}>{fcfa(l.gain)}</td></tr>
        ))}</tbody>
      </table>
      <div className="row2 inset">
        <div className="field"><label htmlFor="se">Emails par document</label><input className="input" id="se" type="number" min={0} value={emails} onChange={(e) => setEmails(e.target.value)} /></div>
        <div className="field"><label htmlFor="sc">Codes par téléphone pour 100 documents</label><input className="input" id="sc" type="number" min={0} value={codes} onChange={(e) => setCodes(e.target.value)} /></div>
      </div>
      <dl className="result" aria-live="polite">
        <div><dt>Revenus</dt><dd>{fcfa(r.revenue)}</dd></div>
        <div><dt>Dépenses, dont {fcfa(r.fixed)} fixes</dt><dd>{fcfa(r.cost)}</dd></div>
        <div><dt>{r.profit < 0 ? "Perte par mois" : "Bénéfice par mois"}</dt><dd className={r.profit < 0 ? "neg" : "pos"}>{fcfa(Math.abs(r.profit))}</dd></div>
      </dl>
    </section>
  );
}
