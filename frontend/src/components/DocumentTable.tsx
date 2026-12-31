"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, messageOf } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { docStatus } from "@/lib/status";
import type { DocItem, DocList, SignerProgress } from "@/lib/types";
import { Icon } from "./Icon";
import { Badge, ErrorText, toast } from "./ui";

export type DocQuery = { status?: string; q?: string; folder_id?: string; filter?: "watching" | "opened_unsigned" };

/** Where each signer is: shown as a dot, spelled out for the tooltip and screen readers. */
export function progressOf(s: SignerProgress): { tone: string; text: string } {
  if (s.status === "signed") return { tone: "signed", text: `${s.full_name} : signé le ${formatDateTime(s.signed_at!)}` };
  if (s.status === "refused") return { tone: "refused", text: `${s.full_name} : a refusé` };
  if (s.status === "opened") return { tone: "opened", text: `${s.full_name} : vu le ${formatDateTime(s.opened_at!)}, pas encore signé` };
  if (s.status === "notified") return { tone: "waiting", text: `${s.full_name} : reçu, pas encore ouvert` };
  return { tone: "waiting", text: `${s.full_name} : attend son tour` };
}

export function listUrl(query: DocQuery, page: number): string {
  const p = new URLSearchParams();
  for (const k of ["status", "q", "folder_id", "filter"] as const) if (query[k]) p.set(k, query[k]!);
  p.set("page", String(page));
  return `/api/documents?${p}`;
}

/** Document list of the dashboard and the vault. rowAction replaces the default "Relancer"; bump refresh to reload. */
export function DocumentTable({ query, empty, rowAction, refresh = 0 }:
  { query: DocQuery; empty?: React.ReactNode; rowAction?: (d: DocItem) => React.ReactNode; refresh?: number }) {
  const router = useRouter();
  const [items, setItems] = useState<DocItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const key = listUrl(query, 1);

  useEffect(() => {
    let live = true;
    setItems(null);
    setError(null);
    setPage(1);
    api<DocList>(key).then(
      (r) => live && (setItems(r.items), setTotal(r.total)),
      (e) => live && setError(messageOf(e)),
    );
    return () => { live = false; };
  }, [key, refresh]);

  async function more() {
    try {
      const r = await api<DocList>(listUrl(query, page + 1));
      setItems((cur) => [...(cur ?? []), ...r.items]);
      setTotal(r.total);
      setPage(page + 1);
    } catch (e) {
      setError(messageOf(e));
    }
  }

  async function remind(id: string) {
    try {
      await api(`/api/documents/${id}/remind`, { method: "POST" });
      toast("Relance envoyée");
    } catch (e) {
      toast(messageOf(e));
    }
  }

  if (error) return <div className="empty"><ErrorText>{error}</ErrorText></div>;
  if (!items) return <div className="skel rows" aria-busy="true"><span className="sr">Chargement…</span><i /><i /><i /><i /></div>;
  if (!items.length)
    return empty ?? (
      <div className="empty">
        <p className="muted">Aucun document pour l&apos;instant.</p>
        <Link className="btn" href="/documents/nouveau"><Icon name="plus" />Nouveau document</Link>
      </div>
    );

  return (
    <>
      <table className="table">
        <thead>
          <tr><th>Document</th><th className="hide-sm">Signataires</th><th>Statut</th><th className="hide-sm">Dernière activité</th><th><span className="sr">Actions</span></th></tr>
        </thead>
        <tbody>
          {items.map((d) => (
            <tr key={d.id} onClick={() => router.push(`/documents/${d.id}`)}>
              <td>
                <div className="doc-name">
                  <span className="doc-ico" />
                  <span>
                    <Link href={`/documents/${d.id}`} style={{ textDecoration: "none" }} onClick={(e) => e.stopPropagation()}>{d.title}</Link>
                    <span className="muted small" style={{ display: "block", fontWeight: 400 }}>{d.ref}{d.watching && <span className="tag">En suivi</span>}</span>
                  </span>
                </div>
              </td>
              <td className="hide-sm small muted">
                {d.signers.length ? (
                  <span className="dots">
                    {d.signers.map((s, i) => { const p = progressOf(s); return <span key={i} className={`dot ${p.tone}`} title={p.text}><span className="sr">{p.text}</span></span>; })}
                    <span aria-hidden="true">{d.signers_done} sur {d.signers_total}</span>
                  </span>
                ) : "—"}
              </td>
              <td><Badge {...docStatus(d.status, d.signers_done)} /></td>
              <td className="hide-sm muted small">{formatDateTime(d.updated_at)}</td>
              <td className="act-cell" onClick={(e) => e.stopPropagation()}>
                {rowAction ? rowAction(d) : d.status === "sent" && !d.watching && (
                  <button type="button" className="btn ghost rowact small" onClick={(e) => { e.stopPropagation(); remind(d.id); }}>Relancer</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {items.length < total && (
        <div className="empty" style={{ padding: 16 }}><button type="button" className="btn ghost" onClick={more}>Charger plus</button></div>
      )}
    </>
  );
}
