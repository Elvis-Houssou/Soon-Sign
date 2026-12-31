"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { Badge, Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { docStatus, signerStatusLabel } from "@/lib/status";
import type { DocDetail } from "@/lib/types";
import { Journal } from "./Journal";

type Confirm = { title: string; text: string; label: string; run: () => Promise<void> } | null;

const download = (id: string) => `/api/versions/${id}/download`;
const MODE = { approval: "Lu et approuvé", read_required: "Lu et approuvé, lecture complète obligatoire", receipt: "Accusé de réception" };
type Colleague = { id: string; full_name: string };

export function Detail({ id, isAdmin }: { id: string; isAdmin: boolean }) {
  const router = useRouter();
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [colleagues, setColleagues] = useState<Colleague[] | null>(null);

  const load = useCallback(() => api<DocDetail>(`/api/documents/${id}`).then(setDoc, (e) => setError(messageOf(e))), [id]);
  useEffect(() => { load(); }, [load]);

  async function act(run: () => Promise<unknown>, done?: string) {
    if (busy) return;
    setBusy(true);
    try {
      await run();
      if (done) toast(done);
      await load();
    } catch (e) {
      toast(messageOf(e));
    }
    setBusy(false);
  }

  if (error) return <ErrorText>{error}</ErrorText>;
  if (!doc) return <p className="muted">Chargement…</p>;

  const trashed = doc.deleted_at !== null;
  const st = docStatus(doc.status, doc.signers.filter((s) => s.status === "signed").length);
  const final = doc.versions.findLast((v) => v.kind === "final");
  const cert = doc.versions.findLast((v) => v.kind === "certificate");

  return (
    <>
      <div className="top">
        <div>
          <h1>{doc.title}</h1>
          <p className="muted">
            <span>{doc.ref}</span> · <Badge label={trashed ? "Dans la corbeille" : st.label} cls={trashed ? "b-expire" : st.cls} />
            {trashed && <> <Badge label={st.label} cls={st.cls} /></>}
          </p>
        </div>
        {doc.can_edit && <div className="row">
          {!trashed && doc.status === "sent" && <>
            <button type="button" className="btn" disabled={busy} onClick={() => act(() => api(`/api/documents/${id}/remind`, { method: "POST" }), "Relance envoyée")}>Relancer</button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => setConfirm({
              title: "Annuler l'envoi ?", label: "Annuler l'envoi",
              text: "Les liens de signature ne fonctionneront plus. Les signatures déjà faites restent dans le journal.",
              run: () => act(() => api(`/api/documents/${id}/cancel`, { method: "POST" }), "Envoi annulé"),
            })}>Annuler l&apos;envoi</button>
          </>}
          {!trashed && doc.status !== "sent" && (
            <button type="button" className="btn ghost" disabled={busy}
              onClick={() => act(() => api(`/api/documents/${id}`, { method: "DELETE" }), "Document mis à la corbeille")}>Mettre à la corbeille</button>
          )}
          {trashed && <>
            <button type="button" className="btn" disabled={busy} onClick={() => act(() => api(`/api/documents/${id}/restore`, { method: "POST" }), "Document restauré")}>Restaurer</button>
            {isAdmin && (
              <button type="button" className="btn ghost danger" disabled={busy} onClick={() => setConfirm({
                title: "Supprimer définitivement ?", label: "Supprimer définitivement",
                text: "Cette action est définitive. Le document, ses versions et son journal seront effacés.",
                run: async () => {
                  try {
                    await api(`/api/documents/${id}?permanent=true`, { method: "DELETE" });
                    toast("Document supprimé");
                    router.push("/coffre-fort?vue=corbeille");
                  } catch (e) { toast(messageOf(e)); }
                },
              })}>Supprimer définitivement</button>
            )}
          </>}
        </div>}
      </div>
      {!doc.can_edit && <p className="hint" style={{ marginTop: -8, marginBottom: 16 }}>Vous suivez ce document. Seul son expéditeur peut le relancer ou le modifier.</p>}

      <div className="detail-grid">
        <div className="stack">
          {final && cert && (
            <div className="panel seal">
              <Icon name="shield" size={20} />
              <div className="stack" style={{ gap: 10 }}>
                <span><b>Document scellé.</b> Toute modification serait détectée.</span>
                <div className="row">
                  <a className="btn" href={download(final.id)}><Icon name="down" size={16} /> Télécharger le document signé</a>
                  <a className="btn ghost" href={download(cert.id)}><Icon name="shield" size={16} /> Certificat de preuve</a>
                </div>
              </div>
            </div>
          )}
          <section className="panel" style={{ padding: 20 }}>
            <h2>Destinataires</h2>
            <ul className="signers" aria-label="Signataires">
              {doc.signers.map((s) => (
                <li key={s.id}>
                  <div>
                    <b>{s.full_name}</b>
                    <div className="small muted">{[s.email, s.channel !== "email" ? `${s.phone} (lien WhatsApp)` : null].filter(Boolean).join(" · ")}
                      {s.role === "cc" ? " · reçoit une copie" : ""}</div>
                    {s.refuse_reason && <div className="small">Motif : « {s.refuse_reason} »</div>}
                    {s.verify_blocked && (
                      <div className="small" style={{ color: "var(--refus)", marginTop: 4 }}>
                        Lien bloqué : 5 numéros incorrects saisis.{" "}
                        {doc.can_edit && <button type="button" className="btn ghost small" disabled={busy}
                          onClick={() => act(() => api(`/api/documents/${id}/signers/${s.id}/unblock`, { method: "POST" }), "Lien débloqué")}>Débloquer</button>}
                      </div>
                    )}
                    {s.sign_url && (
                      <div className="row" style={{ gap: 6, marginTop: 6 }}>
                        <button type="button" className="btn ghost small" onClick={() => navigator.clipboard.writeText(s.sign_url!)
                          .then(() => toast("Lien copié"), () => toast("Copie impossible"))}>Copier le lien</button>
                        <a className="btn ghost small" target="_blank" rel="noopener noreferrer"
                          href={`https://wa.me/?text=${encodeURIComponent(`${doc.title} : merci de ${doc.mode === "receipt" ? "confirmer la réception de" : "signer"} ce document ici ${s.sign_url}`)}`}>WhatsApp</a>
                      </div>
                    )}
                  </div>
                  <div className="small" style={{ textAlign: "right" }}>
                    {s.role === "signer" && <div>{s.signed_at ? `${doc.mode === "receipt" ? "Reçu" : "Signé"} le ${formatDateTime(s.signed_at)}` : signerStatusLabel(s.status)}</div>}
                    {s.role === "signer" && s.opened_at && <div className="muted">Vu le {formatDateTime(s.opened_at)}</div>}
                    {s.pages_viewed.length > 0 && <div className="muted">{s.pages_viewed.length} {s.pages_viewed.length > 1 ? "pages lues" : "page lue"}</div>}
                  </div>
                </li>
              ))}
            </ul>
          </section>
          <section className="panel" style={{ padding: 20 }}>
            <h2>Collègues en suivi</h2>
            {doc.watchers.length === 0 && <p className="small muted">Personne d&apos;autre ne suit ce document.</p>}
            <ul className="signers" aria-label="Collègues en suivi">
              {doc.watchers.map((w) => (
                <li key={w.id}><b>{w.full_name}</b>
                  {doc.can_edit && <button type="button" className="btn quiet small" disabled={busy} aria-label={`Retirer ${w.full_name} du suivi`}
                    onClick={() => act(() => api(`/api/documents/${id}/watchers/${w.id}`, { method: "DELETE" }), "Collègue retiré du suivi")}>Retirer</button>}
                </li>
              ))}
            </ul>
            {doc.can_edit && !trashed && (colleagues === null
              ? <button type="button" className="btn ghost small" onClick={() => api<Colleague[]>("/api/colleagues").then(setColleagues, (e) => toast(messageOf(e)))}>
                  <Icon name="plus" size={16} />Ajouter un collègue</button>
              : <select className="input" aria-label="Collègue à mettre en suivi" value="" onChange={(e) => {
                  const uid = e.target.value;
                  setColleagues(null);
                  if (uid) act(() => api(`/api/documents/${id}/watchers`, { method: "POST", json: { user_id: uid } }), "Collègue mis en suivi");
                }}>
                  <option value="">Choisir un collègue…</option>
                  {colleagues.filter((c) => !doc.watchers.some((w) => w.id === c.id)).map((c) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
                </select>)}
          </section>
          <section className="panel" style={{ padding: 20 }}>
            <h2>Journal</h2>
            <Journal events={doc.events} signers={doc.signers} />
          </section>
        </div>
        <aside className="panel" style={{ padding: 20, alignSelf: "start" }}>
          <dl className="kv" style={{ marginTop: 0, paddingTop: 0, borderTop: 0 }}>
            <dt>Créé le</dt><dd>{formatDate(doc.created_at)}</dd>
            {doc.sent_at && <><dt>Envoyé le</dt><dd>{formatDateTime(doc.sent_at)}</dd></>}
            {doc.expires_at && <><dt>À signer avant le</dt><dd>{formatDate(doc.expires_at)}</dd></>}
            <dt>Signature</dt><dd>{MODE[doc.mode]}</dd>
            <dt>Niveau</dt><dd>{doc.signature_level === "advanced" ? "Avancée, identité vérifiée à l'ouverture" : "Simple"}</dd>
          </dl>
          {doc.retention_until && <p className="small muted" style={{ marginTop: 12 }}>Conservé jusqu&apos;au {formatDate(doc.retention_until)}</p>}
          <h3 style={{ marginTop: 18 }}>Versions</h3>
          <ol className="versions" aria-label="Versions">
            {doc.versions.map((v) => (
              <li key={v.id} className={v.kind === "final" ? "final" : undefined} title={`SHA-256 ${v.sha256.slice(0, 12)}…`}>
                <span>{v.label}<time dateTime={v.created_at}>{formatDateTime(v.created_at)}</time></span>
                <a href={download(v.id)} aria-label={`Télécharger ${v.label}`}>PDF</a>
              </li>
            ))}
          </ol>
        </aside>
      </div>

      <Dialog open={confirm !== null} onClose={() => setConfirm(null)} title={confirm?.title ?? ""}>
        <p>{confirm?.text}</p>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn ghost" onClick={() => setConfirm(null)}>Garder</button>
          <button type="button" className="btn danger" onClick={() => { const c = confirm; setConfirm(null); c?.run(); }}>{confirm?.label}</button>
        </div>
      </Dialog>
    </>
  );
}
