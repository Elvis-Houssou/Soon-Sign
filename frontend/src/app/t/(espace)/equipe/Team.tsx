"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { Badge, Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";

type Member = { id: string; email: string; full_name: string; role: "admin" | "member"; status: "active" | "invited" | "disabled" };

const STATUS = { active: ["Actif", "b-termine"], invited: ["Invitation envoyée", "b-envoye"], disabled: ["Désactivé", "b-expire"] } as const;
const ROLE = { admin: "Administrateur", member: "Membre" };

export function Team({ meId }: { meId: string }) {
  const [team, setTeam] = useState<Member[] | null>(null);
  const [inviting, setInviting] = useState(false);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [form, setForm] = useState({ email: "", full_name: "", role: "member" });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const busy = useRef(false);

  const load = useCallback(() => api<Member[]>("/api/team").then(setTeam, (e) => toast(messageOf(e))), []);
  useEffect(() => { load(); }, [load]);

  async function run(fn: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try { await fn(); await load(); } catch (e) { setError(messageOf(e)); }
    busy.current = false;
    setPending(false);
  }

  const invite = () => run(async () => {
    const body = { email: form.email.trim(), full_name: form.full_name.trim(), role: form.role };
    await api("/api/team/invite", { method: "POST", json: body });
    toast(`Invitation envoyée à ${body.email}`);
    setInviting(false);
    setForm({ email: "", full_name: "", role: "member" });
  });

  const remove = (m: Member) => run(async () => {
    await api(`/api/team/${m.id}`, { method: "DELETE" });
    toast(`${m.full_name} a été retiré·e de l'équipe`);
    setRemoving(null);
  });

  return (
    <>
      <div className="top">
        <div><h1>Équipe</h1><p className="muted">Les personnes qui envoient des documents au nom de votre entreprise.</p></div>
        <button type="button" className="btn" onClick={() => { setError(null); setInviting(true); }}><Icon name="plus" size={16} />Inviter</button>
      </div>
      <section className="panel">
        <table className="table">
          <thead><tr><th>Nom</th><th className="hide-sm">Email</th><th>Rôle</th><th>Statut</th><th><span className="sr">Actions</span></th></tr></thead>
          <tbody>
            {team?.map((m) => (
              <tr key={m.id}>
                <td><b>{m.full_name}</b>{m.id === meId && <span className="small muted"> (vous)</span>}</td>
                <td className="hide-sm muted">{m.email}</td>
                <td>{ROLE[m.role]}</td>
                <td><Badge label={STATUS[m.status][0]} cls={STATUS[m.status][1]} /></td>
                <td style={{ textAlign: "right" }}>
                  {m.id !== meId && m.status !== "disabled" && (
                    <button type="button" className="btn quiet small" aria-label={`Retirer ${m.full_name}`} onClick={() => { setError(null); setRemoving(m); }}>Retirer</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!team && <p className="muted" style={{ padding: 16 }}>Chargement…</p>}
      </section>

      <Dialog open={inviting || removing !== null} onClose={() => { setInviting(false); setRemoving(null); }}
        title={removing ? `Retirer ${removing.full_name} ?` : "Inviter un collaborateur"}>
        {removing ? (
          <div className="stack">
            <p>{removing.full_name} ne pourra plus se connecter. Ses documents restent dans le coffre-fort.</p>
            <ErrorText>{error}</ErrorText>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn ghost" onClick={() => setRemoving(null)}>Garder</button>
              <button type="button" className="btn danger" disabled={pending} onClick={() => remove(removing)}>Retirer</button>
            </div>
          </div>
        ) : (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); invite(); }}>
            <div className="field"><label htmlFor="inv-email">Email</label>
              <input className="input" id="inv-email" type="email" required maxLength={254} autoFocus value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div className="field"><label htmlFor="inv-name">Nom complet</label>
              <input className="input" id="inv-name" required maxLength={200} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></div>
            <div className="field"><label htmlFor="inv-role">Rôle</label>
              <select className="input" id="inv-role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                <option value="member">Membre : envoie et suit ses documents</option>
                <option value="admin">Administrateur : gère aussi l&apos;équipe et la marque</option>
              </select></div>
            <ErrorText>{error}</ErrorText>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="submit" className="btn" disabled={pending} aria-busy={pending || undefined}>Envoyer l&apos;invitation</button>
            </div>
          </form>
        )}
      </Dialog>
    </>
  );
}
