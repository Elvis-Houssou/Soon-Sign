"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { Badge, Dialog } from "@/components/ui";
import { MonthPicker } from "./Month";
import { Simulator } from "./Simulator";
import { PLANS } from "./TenantForm";
import { fcfa, gigas, monthName, percent, plural, type Finance, type TenantMonth } from "./types";

function Verdict({ t }: { t: { revenue: number; margin: number; free?: boolean } }) {
  return t.free ? <Badge label="Offert" cls="b-partiel" /> : !t.revenue ? <Badge label="Sans revenu" cls="b-brouillon" />
    : t.margin >= 0 ? <Badge label="Rentable" cls="b-termine" /> : <Badge label="À perte" cls="b-refuse" />;
}

/** Income against costs, for everything, for each plan and for each client; then a simulator. */
export function Profit({ finance, onMonth }: { finance: Finance; onMonth: (m: string) => void }) {
  const [open, setOpen] = useState<TenantMonth | null>(null);
  const { total } = finance, loss = total.margin < 0;
  const plans = (Object.keys(PLANS) as (keyof typeof PLANS)[]).map((plan) => {
    const list = finance.tenants.filter((t) => t.plan === plan), sum = (k: "revenue" | "cost" | "margin") => list.reduce((s, t) => s + t[k], 0);
    return { plan, count: list.length, free: list.filter((t) => t.free).length, revenue: sum("revenue"), cost: sum("cost"), margin: sum("margin") };
  });
  const clients = finance.tenants.toSorted((a, b) => b.margin - a.margin);
  const name = (id: string) => finance.prices.find((p) => p.id === id)?.name ?? id;

  return <>
    <MonthPicker finance={finance} onChange={onMonth} />
    <div className="stats four">
      <div><Icon name="card" size={20} /><b>{fcfa(total.revenue)}</b><span>de revenus</span></div>
      <div><Icon name="up" size={20} /><b>{fcfa(total.cost)}</b><span>de dépenses{total.estimated && ", en partie estimées"}</span></div>
      <div><Icon name={loss ? "x" : "check"} size={20} /><b className={loss ? "neg" : ""}>{fcfa(Math.abs(total.margin))}</b><span>{loss ? "de perte" : "de bénéfice"}</span></div>
      <div><Icon name="tpl" size={20} /><b>{percent(total.margin, total.revenue)}</b><span>des revenus restent après les dépenses</span></div>
    </div>
    <p className="muted small note">Un paiement compte pour les mois qu&apos;il couvre, pas pour le jour où il arrive : il peut donc apparaître plus tard ici que dans Paiements. Les emails, codes et documents sont comptés à chaque entreprise selon son utilisation ; le serveur, la base et le reste sont partagés à parts égales.</p>

    <section className="panel block" aria-labelledby="byplan"><h2 id="byplan">Par offre</h2>
      <table className="table ledger flat">
        <thead><tr><th>Offre</th><th className="r">Revenus</th><th className="r">Dépenses</th><th className="r">Reste</th><th>Bilan</th></tr></thead>
        <tbody>{plans.map((p) => (
          <tr key={p.plan}><td><b>{PLANS[p.plan]}</b><div className="small muted">{plural(p.count, "entreprise")}{p.free > 0 && `, dont ${p.free} offerte${p.free > 1 ? "s" : ""}`}</div></td>
            <td data-l="Revenus" className="r amount">{fcfa(p.revenue)}</td><td data-l="Dépenses" className="r amount">{fcfa(p.cost)}</td>
            <td data-l="Reste" className={`r amount ${p.margin < 0 ? "neg" : ""}`}>{fcfa(p.margin)}</td>
            <td data-l="Bilan">{p.count === 0 ? <span className="muted">Aucun client</span> : <Verdict t={{ ...p, free: p.free === p.count }} />}</td></tr>
        ))}</tbody>
      </table></section>

    <section className="panel block" aria-labelledby="byclient"><h2 id="byclient">Par entreprise</h2>
      {clients.length === 0 ? <p className="muted inset">Aucune entreprise ce mois-là.</p> : (
        <table className="table ledger">
          <thead><tr><th>Entreprise</th><th>Utilisation</th><th className="r">Revenus</th><th className="r">Dépenses</th><th className="r">Reste</th><th>Bilan</th></tr></thead>
          <tbody>{clients.map((t) => (
            <tr key={t.id} onClick={() => setOpen(t)}>
              <td><button type="button" className="link" onClick={(e) => { e.stopPropagation(); setOpen(t); }}>{t.name}</button><div className="small muted">{PLANS[t.plan]}</div></td>
              <td data-l="Utilisation">{plural(t.document, "document")}, {gigas(t.storage)}{t.over && <div className="small urgent">Plus que son offre</div>}</td>
              <td data-l="Revenus" className="r amount">{fcfa(t.revenue)}</td><td data-l="Dépenses" className="r amount">{fcfa(t.cost)}</td>
              <td data-l="Reste" className={`r amount ${t.margin < 0 ? "neg" : ""}`}>{fcfa(t.margin)}</td><td data-l="Bilan"><Verdict t={t} /></td>
            </tr>
          ))}</tbody>
        </table>
      )}</section>

    <Simulator prices={finance.prices} />

    <Dialog open={open !== null} onClose={() => setOpen(null)} title={open?.name ?? ""}>
      {open && <div className="stack">
        <p className="muted">Bilan de {monthName(finance.month)}, offre {PLANS[open.plan]}.</p>
        <table className="figures"><caption>Ce qu&apos;elle a utilisé</caption><tbody>
          <tr><th scope="row">Documents envoyés</th><td>{plural(open.document, "document")}{open.quota && ` sur ${open.quota[0]}`}</td></tr>
          <tr><th scope="row">Documents gardés</th><td>{gigas(open.storage)}{open.quota && ` sur ${open.quota[1]} Go`}</td></tr>
          <tr><th scope="row">Emails</th><td>{plural(open.email, "email")}</td></tr>
          <tr><th scope="row">Codes par SMS</th><td>{open.sms.toLocaleString("fr-FR")}</td></tr>
          <tr><th scope="row">Codes par WhatsApp</th><td>{open.whatsapp.toLocaleString("fr-FR")}</td></tr>
        </tbody></table>
        <table className="figures"><caption>Ce qu&apos;elle coûte et rapporte</caption><tbody>
          <tr><th scope="row">Revenus</th><td>{fcfa(open.revenue)}</td></tr>
          {Object.entries(open.by_service).sort((a, b) => b[1] - a[1]).map(([id, n]) => <tr key={id}><th scope="row">{name(id)}</th><td>− {fcfa(n)}</td></tr>)}
        </tbody><tfoot><tr><th scope="row">Reste</th><td className={open.margin < 0 ? "neg" : ""}>{fcfa(open.margin)}</td></tr></tfoot></table>
      </div>}
    </Dialog>
  </>;
}
