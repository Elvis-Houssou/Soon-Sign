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

export function Detail({ id, isAdmin }: { id: string; isAdmin: boolean }) {
  const router = useRouter();
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm>(null);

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
        <div className="row">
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
        </div>
      </div>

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
                    <div className="small muted">{s.email}{s.role === "cc" ? " · reçoit une copie" : ""}</div>
                    {s.refuse_reason && <div className="small">Motif : « {s.refuse_reason} »</div>}
                  </div>
                  <div className="small" style={{ textAlign: "right" }}>
                    {s.role === "signer" && <div>{s.signed_at ? `Signé le ${formatDateTime(s.signed_at)}` : signerStatusLabel(s.status)}</div>}
                    {s.pages_viewed.length > 0 && <div className="muted">{s.pages_viewed.length} {s.pages_viewed.length > 1 ? "pages lues" : "page lue"}</div>}
                  </div>
                </li>
              ))}
            </ul>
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
            <dt>Niveau</dt><dd>{doc.signature_level === "advanced" ? "Avancée, code par email" : "Simple"}</dd>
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
