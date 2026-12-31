"use client";

import { useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";
import { CountUp } from "@/components/CountUp";
import { Icon, type IconName } from "@/components/Icon";
import { SoonSymbol } from "@/components/Logo";
import { Badge, Dialog, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { Expenses } from "./Expenses";
import { Manage } from "./Manage";
import { Profit } from "./Profit";
import { Revenue } from "./Revenue";
import { PLANS, TenantForm } from "./TenantForm";
import { addMonth, ago, BILLING, billingNote, fcfa, gigas, METHODS, monthName, todos, today, type Billing, type Finance, type Payment, type Row } from "./types";

const VIEWS: { id: string; group?: string; label: string; short?: string; icon: IconName; intro: string }[] = [
  { id: "", label: "Vue d'ensemble", short: "Accueil", icon: "home", intro: "L'argent, l'activité et ce qu'il faut suivre." },
  { id: "entreprises", group: "Clients", label: "Entreprises", icon: "team", intro: "Chaque entreprise a son espace, sa marque et ses données, séparés des autres." },
  { id: "paiements", group: "Argent", label: "Paiements", icon: "card", intro: "Tout ce que vous avez reçu, du plus récent au plus ancien." },
  { id: "depenses", label: "Dépenses", icon: "up", intro: "Ce que coûte chaque service, mois par mois." },
  { id: "rentabilite", label: "Rentabilité", icon: "tpl", intro: "Ce qui reste, en tout, par offre et par entreprise." }];
const FILTERS: { label: string; is: Billing[] }[] = [
  { label: "Toutes", is: [] }, { label: "À jour", is: ["paid", "free"] }, { label: "En retard", is: ["late"] },
  { label: "Essai", is: ["trial", "trial_over"] }, { label: "Suspendues", is: ["suspended"] }];

export function Console({ domain }: { domain: string }) {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [finance, setFinance] = useState<Finance | null>(null);
  const [now, setNow] = useState<Finance | null>(null); // the running month, for the overview
  const [month, setMonth] = useState("");
  const [changes, setChanges] = useState(0);
  const [view, setView] = useState("");
  const [filter, setFilter] = useState(0);
  const [creating, setCreating] = useState(false);
  const [managing, setManaging] = useState<Row | null>(null);
  const [confirmSuspend, setConfirmSuspend] = useState(false);

  const load = useCallback(() => Promise.all([api<Row[]>("/api/console/tenants"), api<Payment[]>("/api/console/payments")]).then(([r, p]) => {
    setRows(r);
    setPayments(p);
    setManaging((m) => (m ? r.find((x) => x.id === m.id) ?? null : null));
  }, (e) => toast(messageOf(e))), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { // again after each change: a payment, a price or an invoice moves the balance
    let live = true;
    const current = api<Finance>("/api/console/finance");
    Promise.all([current, month ? api<Finance>(`/api/console/finance?month=${month}`) : current]).then(([c, shown]) => {
      if (!live) return;
      setNow(c);
      setFinance(shown);
    }, (e) => { if (live) toast(messageOf(e)); });
    return () => { live = false; };
  }, [month, payments, changes]);
  useEffect(() => { // the view is in the address: the browser's back button works
    const read = () => setView(location.hash.slice(1));
    read();
    addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);

  async function logout() {
    await api("/api/console/logout", { method: "POST" }).catch(() => undefined);
    router.push("/connexion");
  }

  const close = () => { setCreating(false); setManaging(null); setConfirmSuspend(false); };
  const all = rows ?? [], current = VIEWS.find((v) => v.id === view) ?? VIEWS[0];
  const sent = all.reduce((s, r) => s + r.sent_this_month, 0);
  const receivedNow = payments.filter((p) => p.paid_on.startsWith(today().slice(0, 7))).reduce((s, p) => s + p.amount, 0);
  const used = (k: "email" | "sms" | "whatsapp" | "storage") => (now?.tenants ?? []).reduce((s, t) => s + t[k], 0);
  const paying = all.filter((r) => r.billing === "paid" || r.billing === "late"), late = all.filter((r) => r.billing === "late");
  const sum = (list: Row[]) => list.reduce((s, r) => s + (r.price ?? 0), 0);
  const list = todos(all, now?.tenants.filter((t) => t.over).map((t) => t.id)), kept = FILTERS[filter].is;
  const shown = kept.length ? all.filter((r) => kept.includes(r.billing)) : all;

  return (
    <div className="shell console">
      <aside className="side">
        <div className="tenant"><SoonSymbol size={30} />soon sign</div>
        <p className="tag">Console Soon</p>
        <nav className="nav" aria-label="Console">
          {VIEWS.map((v) => <Fragment key={v.id}>{v.group && <p className="grp">{v.group}</p>}
            <a href={`#${v.id}`} aria-current={current.id === v.id ? "page" : undefined}><Icon name={v.icon} /><span className={v.short && "long"}>{v.label}</span>{v.short && <span className="short" aria-hidden="true">{v.short}</span>}</a></Fragment>)}
        </nav>
        <button type="button" className="btn quiet out" onClick={logout}>Se déconnecter</button>
      </aside>
      <main className="main" key={current.id}>
        <div className="top">
          <div><h1>{current.label}</h1>
            <p className="muted">{current.intro}</p></div>
          <button type="button" className="btn" onClick={() => setCreating(true)}><Icon name="plus" size={16} />Nouvelle entreprise</button>
        </div>
        {!rows ? <p className="muted">Chargement…</p> : current.id === "" ? <>
          <h2 className="part">Argent</h2>
          <div className="stats four">
            <div><Icon name="card" size={20} /><b><CountUp value={receivedNow} format={fcfa} /></b><span>reçus ce mois-ci</span></div>
            <div><Icon name="clock" size={20} /><b><CountUp value={sum(paying)} format={fcfa} /></b><span>attendus par mois</span></div>
            <div><Icon name="up" size={20} /><b><CountUp value={now?.total.cost ?? 0} format={fcfa} /></b><span>de dépenses ce mois-ci{now?.total.estimated && ", en partie estimées"}</span></div>
            <div><Icon name={(now?.total.margin ?? 0) < 0 ? "x" : "check"} size={20} /><b className={(now?.total.margin ?? 0) < 0 ? "neg" : ""}><CountUp value={Math.abs(now?.total.margin ?? 0)} format={fcfa} /></b>
              <span>{(now?.total.margin ?? 0) < 0 ? "de perte" : "de bénéfice"} ce mois-ci</span></div>
          </div>
          <h2 className="part">Activité</h2>
          <div className="stats four">
            <div><Icon name="team" size={20} /><b><CountUp value={all.filter((r) => r.status !== "suspended").length} /></b><span>entreprises ouvertes, dont {all.filter((r) => r.billing === "trial").length} à l&apos;essai</span></div>
            <div><Icon name="doc" size={20} /><b><CountUp value={sent} /></b><span>documents envoyés ce mois-ci</span></div>
            <div><Icon name="mail" size={20} /><b><CountUp value={used("email")} /></b><span>emails et {(used("sms") + used("whatsapp")).toLocaleString("fr-FR")} codes par téléphone ce mois-ci</span></div>
            <div><Icon name="vault" size={20} /><b>{gigas(used("storage"))}</b><span>de documents gardés</span></div>
          </div>
          <div className="overview">
            <section className="panel todo" aria-labelledby="todo">
              <h2 id="todo">À suivre</h2>
              {late.length > 0 && <p className="muted small">{late.length} en retard, soit {fcfa(sum(late))} par mois.</p>}
              {now && now.missing.length > 0 && <p className="small urgent"><Icon name="card" size={14} /><a href="#depenses" onClick={() => setMonth(addMonth(now.month, -1))}>{now.missing.length > 1 ? `${now.missing.length} factures` : "1 facture"} de {monthName(addMonth(now.month, -1))} à saisir</a></p>}
              {list.length === 0 ? <p className="muted">Rien à relancer : tout le monde est à jour.</p> : (
                <ul>{list.map((t) => (
                  <li key={t.row.id}><div><b>{t.row.name}</b><span className={t.urgent ? "small urgent" : "small muted"}>{t.urgent && <Icon name="clock" size={14} />}{t.what}</span></div>
                    <button type="button" className="btn ghost small" aria-label={`Ouvrir ${t.row.name}`} onClick={() => setManaging(t.row)}>Ouvrir</button></li>
                ))}</ul>
              )}
            </section>
            {now && <Revenue history={now.history} />}
          </div>
        </> : current.id === "entreprises" ? (
          <section className="panel">
            <div className="choices bar-top" role="group" aria-label="Filtrer">
              {FILTERS.map((f, i) => (
                <label key={f.label} className="choice"><input type="radio" className="sr" name="filter" checked={filter === i} onChange={() => setFilter(i)} />
                  {f.label} <span className="nb">{f.is.length ? all.filter((r) => f.is.includes(r.billing)).length : all.length}</span></label>
              ))}
            </div>
            <table className="table">
              <thead><tr><th>Entreprise</th><th className="hide-sm">Offre</th><th className="hide-sm">Activité</th><th>Paiement</th><th><span className="sr">Actions</span></th></tr></thead>
              <tbody>
                {shown.map((r) => (
                  <tr key={r.id} onClick={() => setManaging(r)}>
                    <td><b>{r.name}</b><div className="small muted">{r.slug}.{domain}</div></td>
                    <td className="hide-sm">{PLANS[r.plan]}<div className="small muted">{r.price ? `${fcfa(r.price)} / mois` : "Prix à fixer"}</div></td>
                    <td className="hide-sm">{r.never_activated ? "Pas encore activée" : ago(r.last_activity)}<div className="small muted">{r.users} {r.users > 1 ? "utilisateurs" : "utilisateur"}, {r.sent_this_month} {r.sent_this_month > 1 ? "envois" : "envoi"} ce mois-ci</div></td>
                    <td><Badge {...BILLING[r.billing]} /><div className="small muted">{billingNote(r)}</div></td>
                    <td style={{ textAlign: "right" }}><button type="button" className="btn quiet small" aria-label={`Gérer ${r.name}`} onClick={(e) => { e.stopPropagation(); setManaging(r); }}>Gérer</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shown.length === 0 && <p className="muted" style={{ padding: 16 }}>Aucune entreprise ici.</p>}
          </section>
        ) : current.id === "depenses" || current.id === "rentabilite" ? (!finance ? <p className="muted">Chargement…</p>
          : current.id === "depenses" ? <Expenses finance={finance} onMonth={setMonth} onChanged={() => setChanges((n) => n + 1)} /> : <Profit finance={finance} onMonth={setMonth} />
        ) : (
          <section className="panel">
            {payments.length === 0 ? <p className="muted" style={{ padding: 20 }}>Aucun paiement enregistré. Ouvrez une entreprise pour enregistrer le premier.</p> : (
              <table className="table">
                <thead><tr><th>Entreprise</th><th>Montant</th><th className="hide-sm">Moyen</th><th className="hide-sm">Période payée</th><th>Reçu le</th></tr></thead>
                <tbody>{payments.map((p) => (
                  <tr key={p.id} onClick={() => setManaging(all.find((r) => r.id === p.tenant_id) ?? null)}>
                    <td><b>{p.tenant_name}</b></td><td className="amount">{fcfa(p.amount)}</td>
                    <td className="hide-sm">{METHODS[p.method]}{p.reference && <div className="small muted">{p.reference}</div>}</td>
                    <td className="hide-sm">{formatDate(p.covers_from)} au {formatDate(p.covers_until)}</td><td>{formatDate(p.paid_on)}</td>
                  </tr>
                ))}</tbody>
              </table>
            )}
          </section>
        )}
      </main>
      <Dialog open={creating || managing !== null} onClose={close}
        title={creating ? "Nouvelle entreprise" : confirmSuspend ? `Suspendre ${managing?.name} ?` : managing?.name ?? ""}>
        {creating && <TenantForm domain={domain} onCreated={() => { close(); load(); }} />}
        {managing && <Manage key={managing.id} row={managing} payments={payments.filter((p) => p.tenant_id === managing.id)}
          confirmSuspend={confirmSuspend} setConfirmSuspend={setConfirmSuspend} onChanged={load} />}
      </Dialog>
    </div>
  );
}
