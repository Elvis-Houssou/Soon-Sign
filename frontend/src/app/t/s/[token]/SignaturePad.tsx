"use client";

import { useEffect, useRef, useState } from "react";

const MAX_W = 2000, MAX_H = 1000; // backend MAX_PNG_SIZE

/** Crops a drawing to its ink (+ margin), fits it in 2000×1000 and returns base64 PNG without the data: prefix; "" if empty. */
export function trimToB64(canvas: HTMLCanvasElement): string {
  const { width: w, height: h } = canvas;
  const d = canvas.getContext("2d")!.getImageData(0, 0, w, h).data;
  let x0 = w, y0 = h, x1 = -1, y1 = -1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (d[(y * w + x) * 4 + 3]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  }
  if (x1 < 0) return "";
  const m = 8;
  x0 = Math.max(0, x0 - m); y0 = Math.max(0, y0 - m);
  const cw = Math.min(w, x1 + m + 1) - x0, ch = Math.min(h, y1 + m + 1) - y0;
  const s = Math.min(1, MAX_W / cw, MAX_H / ch);
  const out = document.createElement("canvas");
  out.width = Math.max(1, Math.round(cw * s));
  out.height = Math.max(1, Math.round(ch * s));
  out.getContext("2d")!.drawImage(canvas, x0, y0, cw, ch, 0, 0, out.width, out.height);
  return out.toDataURL("image/png").split(",")[1];
}

/** A photo or scan of a handwritten signature → PNG with the paper made transparent. */
export async function imageToB64(file: File): Promise<string> {
  const bmp = await createImageBitmap(file);
  const s = Math.min(1, 900 / bmp.width, 450 / bmp.height); // keeps the PNG well under the 1 MB limit
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * s);
  c.height = Math.round(bmp.height * s);
  const ctx = c.getContext("2d")!;
  ctx.drawImage(bmp, 0, 0, c.width, c.height);
  bmp.close();
  const img = ctx.getImageData(0, 0, c.width, c.height);
  for (let i = 0; i < img.data.length; i += 4) {
    const lum = 0.299 * img.data[i] + 0.587 * img.data[i + 1] + 0.114 * img.data[i + 2];
    if (lum > 190) img.data[i + 3] = 0;
  }
  ctx.putImageData(img, 0, 0);
  return trimToB64(c);
}

/** Finger or mouse signature (pointer events); reports base64 PNG after each stroke, null when cleared. */
export function SignaturePad({ onChange }: { onChange: (pngB64: string | null) => void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const last = useRef<{ x: number; y: number } | null>(null);
  const [empty, setEmpty] = useState(true);

  useEffect(() => {
    const c = ref.current!;
    const ratio = window.devicePixelRatio || 1;
    c.width = Math.round((c.clientWidth || 600) * ratio);
    c.height = Math.round((c.clientHeight || 200) * ratio);
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.lineWidth = 2.4;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#1B2FB3";
  }, []);

  const at = (e: React.PointerEvent) => {
    const r = ref.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  function down(e: React.PointerEvent) {
    e.preventDefault();
    try { ref.current!.setPointerCapture(e.pointerId); } catch { /* pointer already gone: strokes still draw */ }
    last.current = at(e);
  }
  function move(e: React.PointerEvent) {
    if (!last.current) return;
    const ctx = ref.current!.getContext("2d")!;
    const p = at(e);
    ctx.beginPath();
    ctx.moveTo(last.current.x, last.current.y);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
    last.current = p;
  }
  function up() {
    if (!last.current) return;
    last.current = null;
    const b64 = trimToB64(ref.current!);
    setEmpty(!b64);
    onChange(b64 || null);
  }
  function clear() {
    const c = ref.current!;
    c.getContext("2d")!.clearRect(0, 0, c.width, c.height);
    setEmpty(true);
    onChange(null);
  }

  return (
    <div>
      <div className="pad">
        <span className="line" />
        {empty && <span className="ph">Signez ici avec le doigt ou la souris</span>}
        <canvas ref={ref} aria-label="Zone de signature" onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} />
      </div>
      <button type="button" className="btn quiet small" onClick={clear} style={{ marginTop: 4 }}>Effacer</button>
    </div>
  );
}
