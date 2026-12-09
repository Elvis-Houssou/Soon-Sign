import { describe, expect, it, vi } from "vitest";
import { renderPage, type PDFDocumentProxy } from "./pdf";

function fakePdf() {
  let reject!: (e: Error) => void;
  const task = { promise: new Promise<void>((_, r) => (reject = r)), cancel: vi.fn(() => reject(new Error("Rendering cancelled"))) };
  const page = { rotate: 0, getViewport: () => ({ width: 600, height: 848 }), render: vi.fn(() => task) };
  return { pdf: { getPage: async () => page } as unknown as PDFDocumentProxy, task, page };
}

describe("renderPage", () => {
  it("un rendu remplacé est annulé sans erreur", async () => {
    const { pdf, task } = fakePdf();
    const ctl = new AbortController();
    const p = renderPage(pdf, 1, document.createElement("canvas"), 300, 0, ctl.signal);
    await new Promise((r) => setTimeout(r));
    ctl.abort();
    await expect(p).resolves.toBeUndefined();
    expect(task.cancel).toHaveBeenCalled();
  });
  it("déjà annulé : rien n'est dessiné", async () => {
    const { pdf, page } = fakePdf();
    const ctl = new AbortController();
    ctl.abort();
    await renderPage(pdf, 1, document.createElement("canvas"), 300, 0, ctl.signal);
    expect(page.render).not.toHaveBeenCalled();
  });
});
