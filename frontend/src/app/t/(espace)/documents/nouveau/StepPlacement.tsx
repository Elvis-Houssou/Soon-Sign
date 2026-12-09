"use client";

import { useRef, useState } from "react";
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

export function StepPlacement({ initial, pdf, pageCount, onBack, onNext }:
  { initial: Draft; pdf: PDFDocumentProxy | null; pageCount: number; onBack: () => void; onNext: (d: Draft) => void }) {
  const signers = initial.signers.filter((s) => s.role === "signer");
  const [placement, setPlacement] = useState(initial.placement);
  const [initials, setInitials] = useState(initial.initials_each_page);
  const [page, setPage] = useState(pageCount);
  const [fields, setFields] = useState<Record<string, Field>>(() => Object.fromEntries(signers.map((s, i) => [s.key,
    initial.fields[s.key] ?? { page: pageCount, x: i % 2 ? 0.54 : 0.08, y: r4(Math.max(0, 0.8 - Math.floor(i / 2) * 0.12)), w: 0.38, h: 0.1 }])));
  const box = useRef<HTMLDivElement>(null);

  const put = (key: string, f: Field) => setFields((cur) => ({ ...cur, [key]: f }));
  const px = (f: Field) => ({ left: f.x * PAGE_W, top: f.y * pageH(), width: f.w * PAGE_W, height: f.h * pageH() });
  const pageH = () => box.current?.getBoundingClientRect().height || PAGE_W * 1.414;

  function drag(e: React.PointerEvent, key: string, mode: "move" | "size") {
    const f = fields[key];
    const start = { x: e.clientX, y: e.clientY, ...px({ ...f }) };
    const el = e.currentTarget as HTMLElement;
    el.setPointerCapture?.(e.pointerId);
    e.preventDefault();
    e.stopPropagation();
    const size = { width: PAGE_W, height: pageH() };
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
    <div className="stack">
      <div className="place">
        <div>
          <label className="radio">
            <input type="radio" name="pl" checked={placement === "auto"} onChange={() => setPlacement("auto")}
              aria-label="Signature automatique en bas de la dernière page" />
            <span><b>Signature automatique en bas de la dernière page</b><br />
              <span className="small muted">La signature et « Lu et approuvé » se placent côte à côte s&apos;il y a plusieurs signataires.</span></span>
          </label>
          <label className="radio">
            <input type="radio" name="pl" checked={placement === "manual"} onChange={() => setPlacement("manual")} aria-label="Placer les signatures" />
            <span><b>Placer les signatures</b><br /><span className="small muted">Glissez la zone de chaque signataire sur la page. Le coin en bas à droite la redimensionne ; les flèches du clavier la déplacent.</span></span>
          </label>
          <label className="toggle"><input type="checkbox" checked={initials} onChange={(e) => setInitials(e.target.checked)} /> Paraphe sur chaque page</label>
        </div>
        {placement === "manual" && (
          <div className="preview">
            <div className="field" style={{ justifySelf: "start" }}>
              <label htmlFor="pg">Page</label>
              <select className="input" id="pg" value={page} onChange={(e) => setPage(Number(e.target.value))}>
                {Array.from({ length: pageCount }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
              </select>
            </div>
            <div ref={box} style={{ position: "relative", width: PAGE_W, maxWidth: "100%" }}>
              <PdfPage pdf={pdf} page={page} width={PAGE_W} label={`Page ${page} sur ${pageCount}`} />
              {signers.map((s, i) => {
                const f = fields[s.key];
                if (f.page !== page) return null;
                return (
                  <div key={s.key} role="button" tabIndex={0} className="slot" aria-label={`Zone de signature de ${s.full_name}`}
                    style={{ "--c": COLORS[i % COLORS.length], left: `${f.x * 100}%`, top: `${f.y * 100}%`, width: `${f.w * 100}%`, height: `${f.h * 100}%`, cursor: "move", touchAction: "none" } as React.CSSProperties}
                    onPointerDown={(e) => drag(e, s.key, "move")} onKeyDown={(e) => key(e, s.key)}>
                    Lu et approuvé<br />{s.full_name}
                    <span className="grip" aria-hidden="true" onPointerDown={(e) => drag(e, s.key, "size")} />
                  </div>
                );
              })}
            </div>
            <div className="row small">
              {signers.map((s, i) => fields[s.key].page !== page && (
                <button key={s.key} type="button" className="btn quiet" style={{ color: COLORS[i % COLORS.length] }}
                  onClick={() => put(s.key, { ...fields[s.key], page })}>Amener {s.full_name} sur cette page</button>
              ))}
            </div>
          </div>
        )}
      </div>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack}>Retour</button>
        <button type="button" className="btn" onClick={() => onNext({
          ...initial, placement, initials_each_page: initials,
          fields: placement === "manual" ? Object.fromEntries(signers.map((s) => [s.key, fields[s.key]])) : {},
        })}>Continuer</button>
      </div>
    </div>
  );
}
