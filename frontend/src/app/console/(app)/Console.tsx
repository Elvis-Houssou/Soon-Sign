"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { SoonSymbol } from "@/components/Logo";
import { Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { PLANS, TenantForm } from "./TenantForm";

type Row = { id: string; slug: string; name: string; plan: keyof typeof PLANS; status: "trial" | "active" | "suspended";
  users: number; sent_this_month: number; storage_bytes: number | null; trial_ends_at: string | null };

const STATUS = { active: ["Actif", "on"], trial: ["Essai", "trial"], suspended: ["Suspendu", "off"] } as const;

export function Console({ domain }: { domain: string }) {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [managing, setManaging] = useState<Row | null>(null);
  const [confirmSuspend, setConfirmSuspend] = useState(false);

  const load = useCallback(() => api<Row[]>("/api/console/tenants").then((r) => {
    setRows(r);
    setManaging((m) => (m ? r.find((x) => x.id === m.id) ?? null : null));
  }, (e) => toast(messageOf(e))), []);
  useEffect(() => { load(); }, [load]);

  async function logout() {
    await api("/api/console/logout", { method: "POST" }).catch(() => undefined);
    router.push("/connexion");
  }

  const close = () => { setCreating(false); setManaging(null); setConfirmSuspend(false); };
  const sent = rows?.reduce((s, r) => s + r.sent_this_month, 0) ?? 0;

  return (
    <div className="shell console">
      <aside className="side">
        <div className="tenant"><SoonSymbol size={30} />soon sign</div>
        <p className="tag">Console Soon</p>
        <nav className="nav" aria-label="Console">
          <a href="/" aria-current="page"><Icon name="home" /><span>Entreprises</span></a>
        </nav>
        <button type="button" className="btn quiet" style={{ marginTop: "auto", color: "#B7BBD0" }} onClick={logout}>Se déconnecter</button>
      </aside>
      <main className="main">
        <div className="top">
          <div><h1>Entreprises clientes</h1><p className="muted">Chaque entreprise a son espace, sa marque et ses données, séparés des autres.</p></div>
          <button type="button" className="btn" onClick={() => setCreating(true)}><Icon name="plus" size={16} />Nouvelle entreprise</button>
        </div>
        {rows && <div className="facts"><span><b>{rows.length}</b> entreprises</span><span><b>{sent}</b> documents envoyés ce mois-ci</span></div>}
        <section className="panel">
          <table className="table">
            <thead><tr><th>Entreprise</th><th className="hide-sm">Adresse</th><th>Plan</th><th className="hide-sm">Utilisateurs</th><th className="hide-sm">Envois du mois</th><th>Statut</th><th><span className="sr">Actions</span></th></tr></thead>
            <tbody>
              {rows?.map((r) => (
                <tr key={r.id}>
                  <td><b>{r.name}</b></td>
                  <td className="hide-sm muted">{r.slug}.{domain}</td>
                  <td>{PLANS[r.plan]}</td>
                  <td className="hide-sm">{r.users}</td>
                  <td className="hide-sm">{r.sent_this_month}</td>
                  <td><span className={`st ${STATUS[r.status][1]}`}>{STATUS[r.status][0]}{r.status === "trial" && r.trial_ends_at ? ` jusqu'au ${formatDate(r.trial_ends_at)}` : ""}</span></td>
                  <td style={{ textAlign: "right" }}><button type="button" className="btn quiet small" aria-label={`Gérer ${r.name}`} onClick={() => setManaging(r)}>Gérer</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!rows && <p className="muted" style={{ padding: 16 }}>Chargement…</p>}
        </section>
      </main>
      <Dialog open={creating || managing !== null} onClose={close}
        title={creating ? "Nouvelle entreprise" : confirmSuspend ? `Suspendre ${managing?.name} ?` : managing?.name ?? ""}>
        {creating && <TenantForm domain={domain} onCreated={() => { close(); load(); }} />}
        {managing && <Manage key={managing.id} row={managing} confirmSuspend={confirmSuspend} setConfirmSuspend={setConfirmSuspend} onChanged={load} />}
      </Dialog>
    </div>
  );
}

function Manage({ row, confirmSuspend, setConfirmSuspend, onChanged }:
  { row: Row; confirmSuspend: boolean; setConfirmSuspend: (v: boolean) => void; onChanged: () => void }) {
  const [plan, setPlan] = useState<string>(row.plan);
  const [years, setYears] = useState("10");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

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
      <section className="row" style={{ alignItems: "end" }}>
        <div className="field" style={{ flex: 1 }}><label htmlFor="mplan">Plan</label>
          <select className="input" id="mplan" value={plan} onChange={(e) => setPlan(e.target.value)}>
            {Object.entries(PLANS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></div>
        <button type="button" className="btn ghost" disabled={pending || plan === row.plan} onClick={() => patch({ plan }, "Plan modifié")}>Changer de plan</button>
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
      <ErrorText>{error}</ErrorText>
      <div className="row" style={{ justifyContent: "flex-end", borderTop: "1px solid var(--trait)", paddingTop: 14 }}>
        {row.status === "suspended"
          ? <button type="button" className="btn" disabled={pending} onClick={() => patch({ status: "active" }, "Espace réactivé")}>Réactiver</button>
          : <button type="button" className="btn ghost danger" onClick={() => setConfirmSuspend(true)}>Suspendre</button>}
      </div>
    </div>
  );
}
