import type { Field } from "./draft";

/** Displayed page size, in points. */
export type PageSize = { width: number; height: number };
export const A4: PageSize = { width: 595, height: 842 };

// Same numbers and rules as backend/app/services/stamp.py: the preview shows what the PDF will hold.
export const STAMP = [180, 120] as const;
const MIN_W = 135, AUTO_W = 165, AUTO_GAP = 10, RATIO = STAMP[1] / STAMP[0];
const up = (v: number) => Math.min(1, Math.ceil(v * 1e4) / 1e4);
const down = (v: number) => Math.max(0, Math.floor(v * 1e4 + 1e-6) / 1e4);

/** stamp.py::fit_zone: enlarges a zone too small to be read, kept inside the page. */
export function fitZone(f: Field, p: PageSize): Field {
  const w = Math.max(f.w, up(MIN_W / p.width)), h = Math.max(f.h, up((MIN_W * RATIO) / p.height));
  return { page: f.page, x: Math.min(f.x, down(1 - w)), y: Math.min(f.y, down(1 - h)), w, h };
}

/** stamp.py::auto_zone: where the signatures go by themselves. */
export function autoZone(i: number, count: number, page: number, p: PageSize): Field {
  const room = 0.84 * p.width;
  const cols = Math.max(1, Math.min(count, Math.floor((room + AUTO_GAP) / (MIN_W + AUTO_GAP))));
  const width = Math.min(AUTO_W, (room - AUTO_GAP * (cols - 1)) / cols);
  const w = width / p.width, h = (width * RATIO) / p.height;
  const below = Math.floor((count - 1) / cols) - Math.floor(i / cols);
  return { page, x: cols === 1 ? 0.92 - w : 0.08 + ((i % cols) * (0.84 - w)) / (cols - 1), y: Math.max(0, 0.95 - h - below * (h + 0.01)), w, h };
}

/** First frame offered to signer i when the user places the signatures: the size of the automatic one, two per row. */
export function startZone(i: number, page: number, p: PageSize): Field {
  const { w, h } = autoZone(0, 1, page, p);
  return fitZone({ page, x: i % 2 ? 0.08 : down(0.92 - w), y: down(0.95 - h - Math.floor(i / 2) * (h + 0.01)), w: up(w), h: up(h) }, p);
}
