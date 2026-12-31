"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { PdfPage } from "@/components/PdfPage";
import type { PDFDocumentProxy } from "@/lib/pdf";
import { COLORS, type Draft, type Field } from "./draft";

const r4 = (v: number) => Math.round(v * 1e4) / 1e4;

/** Pixel rect on the displayed page → backend field: fractions, top-left origin, kept inside the page. */
export function toField(rect: { left: number; top: number; width: number; height: number },
  page: { width: number; height: number }, pageNo: number): Field {
  const w = r4(Math.min(1, Math.max(0.02, rect.width / page.width)));
  const h = r4(Math.min(1, Math.max(0.02, rect.height / page.height)));
  let x = r4(Math.min(1 - w, Math.max(0, rect.left / page.width)));
  let y = r4(Math.min(1 - h, Math.max(0, rect.top / page.height)));
  while (x > 0 && x + w > 1) x = r4(x - 1e-4); // float sums like 0.6667 + 0.3333
  while (y > 0 && y + h > 1) y = r4(y - 1e-4);
  return { page: pageNo, x, y, w, h };
}

const PAGE_W = 520;

/** Where the backend puts the signatures by itself: same numbers as backend/app/services/stamp.py::auto_zone. */
const autoField = (i: number, count: number, page: number): Field => {
  const w = (1 - 0.16 - 0.04 * (count - 1)) / count;
  return { page, x: 0.08 + i * (w + 0.04), y: 0.79, w, h: 0.13 };
};

export function StepPlacement({ initial, onChange, pdf, pageCount, onBack, onNext }:
  { initial: Draft; onChange?: (d: Draft) => void; pdf: PDFDocumentProxy | null; pageCount: number; onBack: () => void; onNext: (d: Draft) => void }) {
  const signers = initial.signers.filter((s) => s.role === "signer");
  const [placement, setPlacement] = useState(initial.placement);
  const [initials, setInitials] = useState(initial.initials_each_page);
  const [page, setPage] = useState(pageCount);
  const [fields, setFields] = useState<Record<string, Field>>(() => Object.fromEntries(signers.map((s, i) => [s.key,
    initial.fields[s.key] ?? { page: pageCount, x: i % 2 ? 0.54 : 0.08, y: r4(Math.max(0, 0.8 - Math.floor(i / 2) * 0.12)), w: 0.38, h: 0.1 }])));
  const box = useRef<HTMLDivElement>(null);

  const manual = placement === "manual", shown = manual ? page : pageCount;
  const done = (): Draft => ({ ...initial, placement, initials_each_page: initials,
    fields: manual ? Object.fromEntries(signers.map((s) => [s.key, fields[s.key]])) : {} });
  useEffect(() => { onChange?.(done()); }, [placement, initials, fields]); // eslint-disable-line react-hooks/exhaustive-deps -- kept when the user goes back

  const put = (key: string, f: Field) => setFields((cur) => ({ ...cur, [key]: f }));
  const pageW = () => box.current?.getBoundingClientRect().width || PAGE_W; // narrower than PAGE_W on a phone
  const pageH = () => box.current?.getBoundingClientRect().height || PAGE_W * 1.414;
  const px = (f: Field) => ({ left: f.x * pageW(), top: f.y * pageH(), width: f.w * pageW(), height: f.h * pageH() });

  function drag(e: React.PointerEvent, key: string, mode: "move" | "size") {
    const f = fields[key];
    const start = { x: e.clientX, y: e.clientY, ...px({ ...f }) };
    const el = e.currentTarget as HTMLElement;
    el.setPointerCapture?.(e.pointerId);
    e.preventDefault();
    e.stopPropagation();
    const size = { width: pageW(), height: pageH() };
    const onMove = (m: PointerEvent) => {
      const dx = m.clientX - start.x, dy = m.clientY - start.y;
      put(key, toField(mode === "move"
        ? { left: start.left + dx, top: start.top + dy, width: start.width, height: start.height }
        : { left: start.left, top: start.top, width: start.width + dx, height: start.height + dy }, size, page));
    };
    const onUp = () => { el.removeEventListener("pointermove", onMove); el.removeEventListener("pointerup", onUp); };
    el.addEventListener("pointermove", onMove);
    el.addEventListener("pointerup", onUp);
  }

  function key(e: React.KeyboardEvent, k: string) {
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!d) return;
    e.preventDefault();
    const f = fields[k];
    const size = { width: 100, height: 100 };
    put(k, toField({ left: f.x * 100 + d[0], top: f.y * 100 + d[1], width: f.w * 100, height: f.h * 100 }, size, f.page));
  }

  return (
    <div className="stack wiz">
      <div className="qhead"><div><h2>Où mettre {signers.length > 1 ? "les signatures" : "la signature"}&nbsp;?</h2>
        <p className="muted">Dans la plupart des cas, laissez faire : tout se place en bas de la dernière page.</p></div></div>
      <div className="place">
        <div className="stack">
          <label className="radio">
            <input type="radio" name="pl" checked={!manual} onChange={() => setPlacement("auto")} aria-label="Signature automatique en bas de la dernière page" />
            <span><b>Automatique</b><span className="small muted">En bas de la dernière page{signers.length > 1 ? ", côte à côte" : ""}.</span></span>
          </label>
          <label className="radio">
            <input type="radio" name="pl" checked={manual} onChange={() => setPlacement("manual")} aria-label="Placer les signatures" />
            <span><b>Je choisis l&apos;endroit</b><span className="small muted">Glissez chaque cadre sur la page. Le coin en bas à droite change sa taille.</span></span>
          </label>
          {manual && (
            <ul className="where">
              {signers.map((s, i) => (
                <li key={s.key} style={{ "--c": COLORS[i % COLORS.length] } as React.CSSProperties}>
                  <i aria-hidden="true" /><b>{s.full_name}</b>
                  {fields[s.key].page === page ? <span className="small muted">page {page}</span>
                    : <button type="button" className="linkbtn small" aria-label={`Amener ${s.full_name} sur cette page`} onClick={() => put(s.key, { ...fields[s.key], page })}>Mettre sur la page {page}</button>}
                </li>
              ))}
            </ul>
          )}
          <label className="switch"><input type="checkbox" role="switch" aria-label="Paraphe sur chaque page" checked={initials} onChange={(e) => setInitials(e.target.checked)} />
            <span><b>Paraphe sur chaque page</b><span className="hint">Les initiales de chacun, en bas de toutes les pages.</span></span></label>
        </div>
        <div className="preview">
          {manual && pageCount > 1 && (
            <div className="pager">
              <button type="button" className="btn ghost lt" aria-label="Page précédente" disabled={page === 1} onClick={() => setPage(page - 1)}><Icon name="chevron" size={16} /></button>
              <select className="input" aria-label="Page" value={page} onChange={(e) => setPage(Number(e.target.value))}>
                {Array.from({ length: pageCount }, (_, i) => <option key={i} value={i + 1}>Page {i + 1} sur {pageCount}</option>)}
              </select>
              <button type="button" className="btn ghost rt" aria-label="Page suivante" disabled={page === pageCount} onClick={() => setPage(page + 1)}><Icon name="chevron" size={16} /></button>
            </div>
          )}
          <div ref={box} className="paper">
            <PdfPage pdf={pdf} page={shown} width={PAGE_W} label={`Page ${shown} sur ${pageCount}`} />
            {signers.map((s, i) => {
              const f = manual ? fields[s.key] : autoField(i, signers.length, pageCount);
              if (f.page !== shown) return null;
              const style = { "--c": COLORS[i % COLORS.length], left: `${f.x * 100}%`, top: `${f.y * 100}%`, width: `${f.w * 100}%`, height: `${f.h * 100}%` } as React.CSSProperties;
              const text = <>{initial.mode === "receipt" ? "Reçu" : "Lu et approuvé"}<br />{s.full_name}</>;
              return manual ? (
                <div key={s.key} role="button" tabIndex={0} className="slot free" aria-label={`Zone de signature de ${s.full_name}, flèches pour déplacer`} style={style}
                  onPointerDown={(e) => drag(e, s.key, "move")} onKeyDown={(e) => key(e, s.key)}>
                  {text}
                  <span className="handle" aria-hidden="true" onPointerDown={(e) => drag(e, s.key, "size")} />
                </div>
              ) : <div key={s.key} className="slot" style={style}>{text}</div>;
            })}
          </div>
        </div>
      </div>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack}>Retour</button>
        <button type="button" className="btn" onClick={() => onNext(done())}>Continuer</button>
      </div>
    </div>
  );
}
