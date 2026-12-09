import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SignaturePad, trimToB64 } from "./SignaturePad";

// jsdom has no 2D canvas: a fake context remembers whether anything was drawn.
let inked = false;
beforeEach(() => {
  inked = false;
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    const canvas = this;
    return {
      canvas, lineWidth: 0, lineCap: "", lineJoin: "", strokeStyle: "",
      setTransform: vi.fn(), clearRect: () => (inked = false), beginPath: vi.fn(), moveTo: vi.fn(),
      lineTo: () => (inked = true), stroke: vi.fn(), drawImage: vi.fn(),
      getImageData: (_x: number, _y: number, w: number, h: number) => {
        const data = new Uint8ClampedArray(w * h * 4);
        if (inked) data[((Math.floor(h / 2) * w) + Math.floor(w / 2)) * 4 + 3] = 255;
        return { data, width: w, height: h };
      },
    } as unknown as CanvasRenderingContext2D;
  } as unknown as typeof HTMLCanvasElement.prototype.getContext);
  vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue("data:image/png;base64,iVBORw0KGgo=");
});
afterEach(() => vi.restoreAllMocks());

describe("pavé de signature", () => {
  it("vide → null ; un trait → base64 sans préfixe data:", async () => {
    const onChange = vi.fn();
    render(<SignaturePad onChange={onChange} />);
    const pad = screen.getByLabelText("Zone de signature");
    fireEvent.pointerDown(pad, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(pad, { clientX: 60, clientY: 40, pointerId: 1 });
    fireEvent.pointerUp(pad, { pointerId: 1 });
    const b64 = onChange.mock.calls.at(-1)![0];
    expect(b64).toBe("iVBORw0KGgo=");
    await userEvent.click(screen.getByRole("button", { name: "Effacer" }));
    expect(onChange).toHaveBeenLastCalledWith(null);
  });

  it("trimToB64 : rien de dessiné → chaîne vide", () => {
    const c = document.createElement("canvas");
    c.width = 100; c.height = 50;
    expect(trimToB64(c)).toBe("");
  });
});
