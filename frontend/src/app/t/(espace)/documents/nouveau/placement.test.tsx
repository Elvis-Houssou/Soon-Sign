import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { emptyDraft, type Draft } from "./draft";
import { StepPlacement, toField } from "./StepPlacement";

vi.mock("@/components/PdfPage", () => ({ PdfPage: ({ page }: { page: number }) => <div data-testid="page">{`p${page}`}</div> }));

const draft = (): Draft => ({
  ...emptyDraft(),
  signers: [
    { key: "a", full_name: "Awa", email: "a@x.ci", phone: "", role: "signer" },
    { key: "b", full_name: "Koffi", email: "k@x.ci", phone: "", role: "signer" },
    { key: "c", full_name: "Copie", email: "c@x.ci", phone: "", role: "cc" },
  ],
});

describe("toField", () => {
  it("fractions de la page, origine en haut à gauche", () => {
    expect(toField({ left: 50, top: 700, width: 200, height: 80 }, { width: 600, height: 848 }, 3))
      .toEqual({ page: 3, x: 0.0833, y: 0.8255, w: 0.3333, h: 0.0943 });
  });
  it("une zone qui dépasse est ramenée dans la page", () => {
    const f = toField({ left: 550, top: -20, width: 200, height: 80 }, { width: 600, height: 848 }, 1);
    expect(f.x + f.w).toBeLessThanOrEqual(1);
    expect(f.y).toBe(0);
    expect(f.x).toBeGreaterThanOrEqual(0);
  });
});

describe("étape emplacement", () => {
  it("automatique par défaut", async () => {
    const onNext = vi.fn();
    render(<StepPlacement initial={draft()} pdf={null} pageCount={4} onBack={vi.fn()} onNext={onNext} />);
    expect(screen.getByLabelText(/Signature automatique en bas de la dernière page/)).toBeChecked();
    await userEvent.click(screen.getByLabelText("Paraphe sur chaque page"));
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(onNext.mock.calls[0][0]).toMatchObject({ placement: "auto", fields: {}, initials_each_page: true });
  });

  it("manuel : une zone par signataire sur la dernière page, déplaçable au clavier", async () => {
    const onNext = vi.fn();
    render(<StepPlacement initial={draft()} pdf={null} pageCount={4} onBack={vi.fn()} onNext={onNext} />);
    await userEvent.click(screen.getByLabelText("Placer les signatures"));
    expect(screen.getByTestId("page")).toHaveTextContent("p4");
    expect(screen.getByRole("button", { name: /Zone de signature de Awa/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Zone de signature de Koffi/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Copie/ })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Page"), "2");
    expect(screen.getByTestId("page")).toHaveTextContent("p2");
    expect(screen.queryByRole("button", { name: /Zone de signature/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Amener Awa sur cette page" }));
    const awa = screen.getByRole("button", { name: /Zone de signature de Awa/ });
    for (let i = 0; i < 150; i++) fireEvent.keyDown(awa, { key: "ArrowRight" });
    fireEvent.keyDown(awa, { key: "ArrowUp" });
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    const { placement, fields } = onNext.mock.calls[0][0];
    expect(placement).toBe("manual");
    expect(Object.keys(fields)).toEqual(["a", "b"]);
    expect(fields.a.page).toBe(2);
    expect(fields.a.x + fields.a.w).toBeLessThanOrEqual(1);
    expect(fields.a.x).toBeGreaterThan(0.6);
    expect(fields.b.page).toBe(4);
  });
});
