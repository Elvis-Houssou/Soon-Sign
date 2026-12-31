"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { PdfPage } from "@/components/PdfPage";
import { ErrorText } from "@/components/ui";
import { moved, useReorder } from "@/components/useReorder";
import { api, messageOf } from "@/lib/api";
import type { PDFDocumentProxy } from "@/lib/pdf";

type P = { n: number; rot: number };

/** Reorder, rotate (90° steps) and delete pages; saved as one new version only if something changed. */
export function StepPages({ docId, pageCount, pdf, onDone }:
  { docId: string; pageCount: number; pdf: PDFDocumentProxy | null; onDone: (changed: boolean) => void }) {
  const [pages, setPages] = useState<P[]>(() => Array.from({ length: pageCount }, (_, i) => ({ n: i + 1, rot: 0 })));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const move = (from: number, to: number) => setPages((cur) => moved(cur, from, to));
  const { box, start, dragging } = useReorder<HTMLOListElement>(move, { grid: true });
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
    <div className="stack wiz">
      <div className="qhead"><div><h2>Les pages sont-elles dans le bon ordre&nbsp;?</h2>
        <p className="muted">{pageCount > 1 ? "Glissez une page pour la déplacer. Tournez celles qui sont de travers, retirez celles en trop." : "Tournez la page si elle est de travers."}</p></div></div>
      <ol className="pagegrid" ref={box}>
        {pages.map((p, i) => (
          <li key={p.n} data-key={p.n} className={dragging === String(p.n) ? "held" : undefined}>
            {/* a finger on the page scrolls the screen: on touch screens only the handle drags */}
            <div className="sheet" onPointerDown={(e) => { if (e.pointerType === "mouse") start(e, String(p.n)); }}>
              <PdfPage pdf={pdf} page={p.n} width={140} rotate={p.rot} label={`Page ${p.n}`} />
              <span className="n">{i + 1}</span>
              {pages.length > 1 && <span className="grip" aria-hidden="true" onPointerDown={(e) => { e.stopPropagation(); start(e, String(p.n)); }}><Icon name="grip" /></span>}
            </div>
            <div className="acts">
              <button type="button" className="btn quiet lt" aria-label={`Monter la page ${p.n}`} title="Avancer" disabled={i === 0} onClick={() => move(i, i - 1)}><Icon name="chevron" size={16} /></button>
              <button type="button" className="btn quiet" aria-label={`Pivoter la page ${p.n}`} title="Tourner" onClick={() => rotate(i)}><Icon name="rotate" size={16} /></button>
              <button type="button" className="btn quiet" aria-label={`Supprimer la page ${p.n}`} title="Retirer" disabled={pages.length === 1} onClick={() => remove(i)}><Icon name="x" size={16} /></button>
              <button type="button" className="btn quiet rt" aria-label={`Descendre la page ${p.n}`} title="Reculer" disabled={i === pages.length - 1} onClick={() => move(i, i + 1)}><Icon name="chevron" size={16} /></button>
            </div>
          </li>
        ))}
      </ol>
      <div className="nav-btns">
        <ErrorText>{error}</ErrorText>
        <button type="button" className="btn" onClick={save} disabled={pending} aria-busy={pending || undefined}>Continuer</button>
      </div>
    </div>
  );
}
