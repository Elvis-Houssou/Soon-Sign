"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { CreatedDoc, Folder } from "@/lib/types";
import type { Draft } from "./draft";


type Sent = { id: string; status: string; signers: { id: string; full_name: string; status: string; sign_url: string | null }[] };

// Abidjan is UTC+0 all year: the UTC date is the local date.
const MODE_LABEL = { approval: "Lu et approuvé", read_required: "Lu et approuvé, lecture complète obligatoire",
  receipt: "Accusé de réception" } as const;

const tomorrow = () => new Date(Date.now() + 864e5).toISOString().slice(0, 10);

export function StepRecap({ doc, initial, onBack }: { doc: CreatedDoc; initial: Draft; onBack: () => void }) {
  const [d, setD] = useState(initial);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [pending, setPending] = useState(false);
  const busy = useRef(false); // state is too slow for a double click
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<Sent | null>(null);

  const [colleagues, setColleagues] = useState<{ id: string; full_name: string }[]>([]);
  useEffect(() => { api<Folder[]>("/api/folders").then(setFolders, () => undefined); }, []);
  useEffect(() => { if (d.watchers.length) api<typeof colleagues>("/api/colleagues").then(setColleagues, () => undefined); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function send() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try {
      setSent(await api<Sent>(`/api/documents/${doc.id}/send`, { method: "POST", json: {
        signers: d.signers.map((s) => ({ full_name: s.full_name, email: s.email || null, phone: s.phone || null, role: s.role,
          channel: s.role === "signer" ? s.channel : "email", field: (d.placement === "manual" && d.fields[s.key]) || null })),
        signature_level: d.signature_level, mode: d.mode, watchers: d.watchers, placement: d.placement, sequential: d.sequential,
        initials_each_page: d.initials_each_page, message: d.message.trim(),
        expires_at: d.expires_at || null, folder_id: d.folder_id || null,
      } }));
    } catch (e) {
      setError(messageOf(e));
      busy.current = false;
    }
    setPending(false);
  }

  if (sent) {
    const links = sent.signers.filter((s) => s.sign_url);
    const byLink = d.signers.some((s) => s.role === "signer" && s.channel === "link");
    return (
      <div className="stack">
        <div className="panel" style={{ padding: 24 }}>
          <h2>Document envoyé</h2>
          <p className="muted">{byLink
            ? "Envoyez maintenant leur lien aux destinataires sans email, par WhatsApp ou en le copiant. Les autres le reçoivent par email."
            : "Les signataires le reçoivent par email. Vous pouvez aussi leur transmettre leur lien vous-même."}</p>
        </div>
        <div className="panel" style={{ padding: 20, display: "grid", gap: 14 }}>
          {links.map((s) => (
            <div key={s.id} className="field">
              <label htmlFor={`l-${s.id}`}>{s.full_name}</label>
              <div className="linkbox">
                <input className="input" id={`l-${s.id}`} readOnly value={s.sign_url!} aria-label={`Lien de signature de ${s.full_name}`} />
                <button type="button" className="btn ghost" onClick={() => navigator.clipboard.writeText(s.sign_url!).then(() => toast("Lien copié"), () => toast("Copie impossible : sélectionnez le lien"))}>Copier</button>
                <a className="btn ghost" target="_blank" rel="noopener noreferrer"
                  href={`https://wa.me/?text=${encodeURIComponent(`${doc.title} : merci de signer ce document ici ${s.sign_url}`)}`}>WhatsApp</a>
              </div>
            </div>
          ))}
        </div>
        <div className="nav-btns">
          <Link className="btn ghost" href="/">Tableau de bord</Link>
          <Link className="btn" href={`/documents/${doc.id}`}>Suivre le document</Link>
        </div>
      </div>
    );
  }

  const signers = d.signers.filter((s) => s.role === "signer").map((s) => s.full_name);
  const cc = d.signers.filter((s) => s.role === "cc").map((s) => s.full_name);
  return (
    <div className="stack">
      <div className="recap">
        <div className="panel">
          <div className="field">
            <label htmlFor="msg">Message aux signataires</label>
            <textarea className="input" id="msg" rows={4} maxLength={2000} value={d.message} onChange={(e) => setD({ ...d, message: e.target.value })} />
            <span className="hint">{d.message.length} / 2000</span>
          </div>
          <div className="field">
            <label htmlFor="exp">À signer avant le</label>
            <input className="input" id="exp" type="date" min={tomorrow()} value={d.expires_at} onChange={(e) => setD({ ...d, expires_at: e.target.value })} />
          </div>
          <div className="field">
            <label htmlFor="fold">Classer dans le coffre-fort</label>
            <select className="input" id="fold" value={d.folder_id} onChange={(e) => setD({ ...d, folder_id: e.target.value })}>
              <option value="">Aucun dossier</option>
              {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
          <p className="hint">Les signataires sont relancés automatiquement tous les 3 jours.</p>
        </div>
        <div className="panel">
          <h3>Récapitulatif</h3>
          <dl className="small" style={{ display: "grid", gridTemplateColumns: "auto 1fr", gap: "8px 16px" }}>
            <dt className="muted">Document</dt><dd>{doc.title}, {doc.page_count} {doc.page_count > 1 ? "pages" : "page"}</dd>
            <dt className="muted">Signataires</dt><dd>{signers.join(d.sequential ? ", puis " : ", ")}</dd>
            {cc.length > 0 && <><dt className="muted">En copie</dt><dd>{cc.join(", ")}</dd></>}
            {d.watchers.length > 0 && <><dt className="muted">En suivi</dt>
              <dd>{colleagues.filter((c) => d.watchers.includes(c.id)).map((c) => c.full_name).join(", ") || `${d.watchers.length} collègue(s)`}</dd></>}
            <dt className="muted">Signature</dt><dd>{MODE_LABEL[d.mode]}</dd>
            <dt className="muted">Niveau</dt><dd>{d.signature_level === "advanced" ? "Avancée, identité vérifiée à l'ouverture" : "Simple"}</dd>
            <dt className="muted">Emplacement</dt><dd>{d.placement === "auto" ? "Bas de la dernière page" : "Choisi sur le document"}{d.initials_each_page ? ", paraphe sur chaque page" : ""}</dd>
          </dl>
        </div>
      </div>
      <ErrorText>{error}</ErrorText>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack} disabled={pending}>Retour</button>
        <button type="button" className="btn" onClick={send} disabled={pending} aria-busy={pending || undefined}>Envoyer</button>
      </div>
    </div>
  );
}
