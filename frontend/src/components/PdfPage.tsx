"use client";

import { useEffect, useRef, useState } from "react";
import { renderPage, type PDFDocumentProxy } from "@/lib/pdf";

/** One PDF page on a canvas; with `lazy`, rendered only once it comes within a screen of the viewport. */
export function PdfPage({ pdf, page, width, rotate = 0, lazy = false, label }:
  { pdf: PDFDocumentProxy | null; page: number; width: number; rotate?: number; lazy?: boolean; label?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [near, setNear] = useState(!lazy);

  useEffect(() => {
    if (near || !ref.current) return;
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { rootMargin: "100% 0px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [near]);

  useEffect(() => {
    if (!pdf || !near || !ref.current) return;
    const ctl = new AbortController();
    renderPage(pdf, page, ref.current, width, rotate, ctl.signal).catch((e) => console.error("Rendu PDF impossible", e));
    return () => ctl.abort();
  }, [pdf, page, width, rotate, near]);

  return (
    <canvas ref={ref} role="img" aria-label={label ?? `Page ${page}`}
      style={{ width, aspectRatio: rotate % 180 ? "1.414 / 1" : "1 / 1.414", background: "#fff", display: "block" }} />
  );
}
