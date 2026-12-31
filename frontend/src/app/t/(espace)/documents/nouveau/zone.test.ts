import { describe, expect, it } from "vitest";
import { A4, autoZone, fitZone, startZone } from "./zone";

const A5 = { width: 419.52, height: 595.2 };

describe("zone de signature", () => {
  it("une zone trop petite est agrandie jusqu'à être lisible, sans sortir de la page", () => {
    const f = fitZone({ page: 1, x: 0.69, y: 0.92, w: 0.27, h: 0.075 }, A5);
    expect(f.w * A5.width).toBeGreaterThanOrEqual(135);
    expect(f.h * A5.height).toBeGreaterThanOrEqual(90);
    expect(f.x + f.w).toBeLessThanOrEqual(1);
    expect(f.y + f.h).toBeLessThanOrEqual(1);
    expect(fitZone(f, A5)).toEqual(f);
  });

  it("une zone assez grande ne bouge pas", () => {
    const f = { page: 2, x: 0.1, y: 0.7, w: 0.5, h: 0.2 };
    expect(fitZone(f, A4)).toEqual(f);
  });

  it("automatique : une ligne sur A4 pour trois, deux lignes sur A5", () => {
    const rows = (p: typeof A4) => new Set([0, 1, 2].map((i) => autoZone(i, 3, 1, p).y)).size;
    expect(rows(A4)).toBe(1);
    expect(rows(A5)).toBe(2);
    const alone = autoZone(0, 1, 1, A4); // same values as backend/tests/test_stamp.py
    expect(alone.x + alone.w).toBeCloseTo(0.92);
    expect(alone.w * A4.width).toBeCloseTo(165);
  });

  it("placement à la main : les premiers cadres ne se recouvrent pas et tiennent dans la page", () => {
    const z = [0, 1, 2, 3].map((i) => startZone(i, 1, A4));
    for (const f of z) expect(f.x + f.w <= 1 && f.y >= 0 && f.y + f.h <= 1).toBe(true);
    expect(z[1].x + z[1].w).toBeLessThan(z[0].x);
    expect(z[2].y + z[2].h).toBeLessThanOrEqual(z[0].y);
  });
});
