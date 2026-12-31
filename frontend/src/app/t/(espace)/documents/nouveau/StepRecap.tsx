"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { CreatedDoc, Folder } from "@/lib/types";
import { byPhone, isBoth, type Draft, type Recipient } from "./draft";

type Sent = { id: string; status: string; signers: { id: string; full_name: string; status: string; sign_url: string | null }[] };

// Abidjan is UTC+0 all year: the UTC date is the local date.
const MODE_LABEL = { approval: "Lu et approuvé", read_required: "Lu et approuvé, lecture complète obligatoire",
  receipt: "Accusé de réception" } as const;

const tomorrow = () => new Date(Date.now() + 864e5).toISOString().slice(0, 10);

const PROOF = { none: "Aucune, le lien suffit", email: "Code par email", sms: "Code par SMS", whatsapp: "Code par WhatsApp" } as const;

function proofText(d: Draft): string {
  if (d.verify === "none") return PROOF.none;
  const both = `email et ${d.phone_via === "sms" ? "SMS" : d.phone_via === "whatsapp" ? "WhatsApp" : "téléphone"}`;
  const signers = d.signers.filter((s) => s.role === "signer");
  if (signers.every(isBoth)) return `Par ${both}, les deux`;
  const one = d.verify === "email" && signers.every((s) => s.channel === "link") ? "Numéro de téléphone confirmé" : PROOF[d.verify];
  return signers.some(isBoth) ? `${one} ; par ${both} pour ceux qui reçoivent les deux` : one;
}

const sentBy = (s: Recipient) => (s.role === "cc" ? "copie par email" : s.channel === "both" ? "par email et WhatsApp" : s.channel === "link" ? "par WhatsApp" : "par email");

export function StepRecap({ doc, initial, onChange, onBack, onEdit, onSent }:
  { doc: CreatedDoc; initial: Draft; onChange?: (d: Draft) => void; onBack: () => void; onEdit?: (step: number) => void; onSent?: () => void }) {
  const [d, setD] = useState(initial);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [pending, setPending] = useState(false);
  const busy = useRef(false); // state is too slow for a double click
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<Sent | null>(null);

  const [colleagues, setColleagues] = useState<{ id: string; full_name: string }[]>([]);
  useEffect(() => { api<Folder[]>("/api/folders").then(setFolders, () => undefined); }, []);
  useEffect(() => { if (d.watchers.length) api<typeof colleagues>("/api/colleagues").then(setColleagues, () => undefined); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { onChange?.(d); }, [d]); // eslint-disable-line react-hooks/exhaustive-deps -- kept when the user goes back

  async function send() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try {
      setSent(await api<Sent>(`/api/documents/${doc.id}/send`, { method: "POST", json: {
        signers: d.signers.map((s) => ({ full_name: s.full_name, email: s.email || null, phone: s.phone || null, role: s.role,
          channel: s.role === "signer" ? s.channel : "email", field: (d.placement === "manual" && d.fields[s.key]) || null })),
        signature_level: d.verify === "none" ? "simple" : "advanced", phone_code: d.verify === "sms" || d.verify === "whatsapp", phone_via: d.phone_via, mode: d.mode, watchers: d.watchers, placement: d.placement, sequential: d.sequential,
        initials_each_page: d.initials_each_page, message: d.message.trim(),
        expires_at: d.expires_at || null, folder_id: d.folder_id || null,
      } }));
      onSent?.();
    } catch (e) {
      setError(messageOf(e));
      busy.current = false;
    }
    setPending(false);
  }

  if (sent) {
    // the server answers in the order sent
    const links = sent.signers.map((s, i) => ({ ...s, share: d.signers[i] ? byPhone(d.signers[i]) : false })).filter((s) => s.sign_url);
    const share = links.filter((s) => s.share), others = links.filter((s) => !s.share);
    const row = (s: (typeof links)[number]) => (
      <div key={s.id} className="field">
        <label htmlFor={`l-${s.id}`}>{s.full_name}</label>
        <div className="linkbox">
          <input className="input" id={`l-${s.id}`} readOnly value={s.sign_url!} aria-label={`Lien de signature de ${s.full_name}`} />
          <button type="button" className="btn ghost" onClick={() => navigator.clipboard.writeText(s.sign_url!).then(() => toast("Lien copié"), () => toast("Copie impossible : sélectionnez le lien"))}>Copier</button>
          <a className={s.share ? "btn" : "btn ghost"} target="_blank" rel="noopener noreferrer"
            href={`https://wa.me/?text=${encodeURIComponent(`${doc.title} : merci de signer ce document ici ${s.sign_url}`)}`}>WhatsApp</a>
        </div>
      </div>
    );
    return (
      <div className="stack wiz">
        <div className="panel sent-ok">
          <span className="tick"><Icon name="check" size={26} /></span>
          <div><h2>Document envoyé</h2>
          <p className="muted">{share.length
            ? "Il vous reste à envoyer le lien sur WhatsApp, avec le bouton ci-dessous."
            : "Les signataires le reçoivent par email. Vous n'avez plus rien à faire."}</p></div>
        </div>
        {share.length > 0 && <div className="panel links">{share.map(row)}</div>}
        {others.length > 0 && (
          <details className="panel links" open={share.length === 0}>
            <summary>{share.length ? "Liens de ceux qui reçoivent un email" : "Partager aussi le lien vous-même"}</summary>
            {others.map(row)}
          </details>
        )}
        <div className="nav-btns">
          <Link className="btn ghost" href="/">Tableau de bord</Link>
          <Link className="btn" href={`/documents/${doc.id}`}>Suivre le document</Link>
        </div>
      </div>
    );
  }

  const line = (title: string, body: React.ReactNode, step?: number) => (
    <div><dt>{title}</dt><dd>{body}</dd>
      {step && onEdit && <button type="button" className="linkbtn small" aria-label={`Modifier : ${title.toLowerCase()}`} onClick={() => onEdit(step)}>Modifier</button>}</div>
  );
  const signers = d.signers.filter((s) => s.role === "signer");
  return (
    <div className="stack wiz">
      <div className="qhead"><div><h2>Tout est bon&nbsp;?</h2><p className="muted">Relisez, ajoutez un message si vous voulez, puis envoyez.</p></div></div>
      <div className="recap">
        <dl className="panel sum">
          {line("Document", `${doc.title}, ${doc.page_count} ${doc.page_count > 1 ? "pages" : "page"}`)}
          {line("Destinataires", <ul>{d.signers.map((s) => <li key={s.key}>{s.full_name} <span className="muted small">{sentBy(s)}</span></li>)}</ul>, 2)}
          {signers.length > 1 && line("Ordre", d.sequential ? "Chacun son tour, dans cet ordre" : "Tous en même temps", 2)}
          {d.watchers.length > 0 && line("En suivi", colleagues.filter((c) => d.watchers.includes(c.id)).map((c) => c.full_name).join(", ") || `${d.watchers.length} collègue(s)`, 2)}
          {line("Signature", MODE_LABEL[d.mode], 2)}
          {line("Identité", proofText(d), 2)}
          {line("Emplacement", `${d.placement === "auto" ? "Bas de la dernière page" : "Choisi sur le document"}${d.initials_each_page ? ", paraphe sur chaque page" : ""}`, 3)}
        </dl>
        <div className="stack">
          <div className="field">
            <label htmlFor="msg">Message aux signataires</label>
            <textarea className="input" id="msg" rows={4} maxLength={2000} value={d.message} placeholder="Facultatif" onChange={(e) => setD({ ...d, message: e.target.value })} />
            {d.message && <span className="hint">{d.message.length} / 2000</span>}
          </div>
          <div className="field">
            <label htmlFor="exp">À signer avant le</label>
            <input className="input" id="exp" type="date" min={tomorrow()} value={d.expires_at} onChange={(e) => setD({ ...d, expires_at: e.target.value })} />
            <span className="hint">Facultatif. Les signataires sont relancés tous les 3 jours.</span>
          </div>
          <div className="field">
            <label htmlFor="fold">Classer dans le coffre-fort</label>
            <select className="input" id="fold" value={d.folder_id} onChange={(e) => setD({ ...d, folder_id: e.target.value })}>
              <option value="">Aucun dossier</option>
              {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </div>
        </div>
      </div>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack} disabled={pending}>Retour</button>
        <ErrorText>{error}</ErrorText>
        <button type="button" className="btn" onClick={send} disabled={pending} aria-busy={pending || undefined}>Envoyer</button>
      </div>
    </div>
  );
}
