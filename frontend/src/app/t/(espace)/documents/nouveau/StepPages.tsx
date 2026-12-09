"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { PdfPage } from "@/components/PdfPage";
import { ErrorText } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { PDFDocumentProxy } from "@/lib/pdf";

type P = { n: number; rot: number };

/** Reorder, rotate (90° steps) and delete pages; saved as one new version only if something changed. */
export function StepPages({ docId, pageCount, pdf, onDone }:
  { docId: string; pageCount: number; pdf: PDFDocumentProxy | null; onDone: (changed: boolean) => void }) {
  const [pages, setPages] = useState<P[]>(() => Array.from({ length: pageCount }, (_, i) => ({ n: i + 1, rot: 0 })));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const move = (i: number, d: -1 | 1) => setPages((cur) => {
    const next = [...cur];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    return next;
  });
  const rotate = (i: number) => setPages((cur) => cur.map((p, k) => (k === i ? { ...p, rot: (p.rot + 90) % 360 } : p)));
  const remove = (i: number) => setPages((cur) => cur.filter((_, k) => k !== i));

  async function save() {
    if (pending) return;
    const unchanged = pages.length === pageCount && pages.every((p, i) => p.n === i + 1 && p.rot === 0);
    if (unchanged) return onDone(false);
    setPending(true);
    setError(null);
    try {
      const rotateMap = Object.fromEntries(pages.filter((p) => p.rot).map((p) => [p.n, p.rot]));
      await api(`/api/documents/${docId}/pages`, { method: "POST", json: { order: pages.map((p) => p.n), rotate: rotateMap } });
      onDone(true);
    } catch (e) {
      setError(messageOf(e));
    }
    setPending(false);
  }

  return (
    <div className="stack">
      <p className="muted">Vérifiez les pages : remettez-les dans l&apos;ordre, tournez celles qui sont de travers, supprimez celles en trop.</p>
      <ol className="pagegrid">
        {pages.map((p, i) => (
          <li key={p.n}>
            <PdfPage pdf={pdf} page={p.n} width={140} rotate={p.rot} label={`Page ${p.n}`} />
            <span className="small muted">{i + 1} / {pages.length}</span>
            <div className="row" style={{ gap: 2 }}>
              <button type="button" className="btn quiet" aria-label={`Monter la page ${p.n}`} disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
              <button type="button" className="btn quiet" aria-label={`Descendre la page ${p.n}`} disabled={i === pages.length - 1} onClick={() => move(i, 1)}>↓</button>
              <button type="button" className="btn quiet" aria-label={`Pivoter la page ${p.n}`} onClick={() => rotate(i)}>↻</button>
              <button type="button" className="btn quiet" aria-label={`Supprimer la page ${p.n}`} disabled={pages.length === 1} onClick={() => remove(i)}><Icon name="x" size={16} /></button>
            </div>
          </li>
        ))}
      </ol>
      <ErrorText>{error}</ErrorText>
      <div className="nav-btns">
        <span />
        <button type="button" className="btn" onClick={save} disabled={pending} aria-busy={pending || undefined}>Continuer</button>
      </div>
    </div>
  );
}
