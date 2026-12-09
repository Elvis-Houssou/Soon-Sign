import { afterEach, describe, expect, it, vi } from "vitest";
import { prepareImage } from "./scan";

function stub(width: number, height: number) {
  const ctx = { filter: "none", drawImage: vi.fn() };
  const canvas = {
    width: 0, height: 0,
    getContext: () => ctx,
    toBlob: (cb: (b: Blob) => void, type: string, q: number) => cb(new Blob(["x"], { type: `${type};q=${q}` })),
  };
  vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue({ width, height, close: vi.fn() }));
  const real = document.createElement.bind(document);
  vi.spyOn(document, "createElement").mockImplementation(((tag: string) => (tag === "canvas" ? canvas : real(tag))) as typeof document.createElement);
  return { canvas, ctx };
}

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const photo = new File(["p"], "IMG_0001.jpg", { type: "image/jpeg" });

describe("prepareImage", () => {
  it("réduit le côté le plus long à 2000 px", async () => {
    const { canvas, ctx } = stub(4000, 3000);
    const out = await prepareImage(photo, { bw: false });
    expect([canvas.width, canvas.height]).toEqual([2000, 1500]);
    expect(ctx.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 2000, 1500);
    expect(out.type).toBe("image/jpeg;q=0.85");
    expect(ctx.filter).toBe("none");
  });
  it("n'agrandit jamais", async () => {
    const { canvas } = stub(800, 600);
    await prepareImage(photo, { bw: false });
    expect([canvas.width, canvas.height]).toEqual([800, 600]);
  });
  it("portrait : la hauteur est limitée", async () => {
    const { canvas } = stub(3000, 4000);
    await prepareImage(photo, { bw: false });
    expect([canvas.width, canvas.height]).toEqual([1500, 2000]);
  });
  it("noir et blanc", async () => {
    const { ctx } = stub(1000, 1000);
    await prepareImage(photo, { bw: true });
    expect(ctx.filter).toMatch(/grayscale\(1\)/);
  });
});
