import type { PDFDocumentProxy } from "pdfjs-dist";

export type { PDFDocumentProxy };

// Loaded on demand: pdf.js touches browser-only globals at import time.
async function pdfjs() {
  const lib = await import("pdfjs-dist");
  if (!lib.GlobalWorkerOptions.workerSrc)
    lib.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();
  return lib;
}

export async function loadPdf(src: string | ArrayBuffer): Promise<PDFDocumentProxy> {
  const lib = await pdfjs();
  return lib.getDocument(typeof src === "string" ? { url: src, withCredentials: true } : { data: new Uint8Array(src) }).promise;
}

/** Renders page n (1-based) into the canvas at the given CSS width, sharp on high-density screens. */
export async function renderPage(pdf: PDFDocumentProxy, n: number, canvas: HTMLCanvasElement, width: number, rotate = 0,
  signal?: AbortSignal): Promise<void> {
  const page = await pdf.getPage(n);
  if (signal?.aborted) return;
  const base = page.getViewport({ scale: 1, rotation: (page.rotate + rotate) % 360 });
  const ratio = window.devicePixelRatio || 1;
  const viewport = page.getViewport({ scale: (width / base.width) * ratio, rotation: (page.rotate + rotate) % 360 });
  canvas.width = Math.floor(viewport.width);
  canvas.height = Math.floor(viewport.height);
  canvas.style.width = `${width}px`;
  // the height follows the real width, even when CSS makes the canvas narrower: the page is never stretched
  canvas.style.height = "auto";
  canvas.style.aspectRatio = `${canvas.width} / ${canvas.height}`;
  const task = page.render({ canvas, viewport });
  // A canvas takes one render at a time: a newer render (page or rotation change) cancels this one.
  signal?.addEventListener("abort", () => task.cancel());
  await task.promise.catch((e) => { if (!signal?.aborted) throw e; });
}

/** The latest version of a draft as bytes. */
export async function fetchLatestPdf(docId: string): Promise<ArrayBuffer> {
  const res = await fetch(`/api/documents/${docId}`, { credentials: "same-origin" });
  const doc = (await res.json()) as { versions: { id: string }[] };
  const last = doc.versions[doc.versions.length - 1];
  const file = await fetch(`/api/versions/${last.id}/download`, { credentials: "same-origin" });
  if (!file.ok) throw new Error("PDF introuvable");
  return file.arrayBuffer();
}
