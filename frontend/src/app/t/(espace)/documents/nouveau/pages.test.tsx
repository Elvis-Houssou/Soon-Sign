import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StepPages } from "./StepPages";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
vi.mock("@/components/PdfPage", () => ({
  PdfPage: ({ page, rotate }: { page: number; rotate?: number }) => <div data-testid="thumb">{`p${page}r${rotate ?? 0}`}</div>,
}));

beforeEach(() => api.mockReset());

const thumbs = () => screen.getAllByTestId("thumb").map((t) => t.textContent);

describe("étape pages", () => {
  it("une vignette par page", () => {
    render(<StepPages docId="d1" pageCount={3} pdf={null} onDone={vi.fn()} />);
    expect(thumbs()).toEqual(["p1r0", "p2r0", "p3r0"]);
  });

  it("sans changement : aucune requête", async () => {
    const onDone = vi.fn();
    render(<StepPages docId="d1" pageCount={3} pdf={null} onDone={onDone} />);
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(api).not.toHaveBeenCalled();
    expect(onDone).toHaveBeenCalledWith(false);
  });

  it("monter, pivoter, supprimer puis enregistrer", async () => {
    api.mockResolvedValue({ page_count: 2 });
    const onDone = vi.fn();
    render(<StepPages docId="d1" pageCount={3} pdf={null} onDone={onDone} />);
    await userEvent.click(screen.getByRole("button", { name: "Monter la page 2" }));
    expect(thumbs()).toEqual(["p2r0", "p1r0", "p3r0"]);
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 2" }));
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 2" }));
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 3" }));
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 3" }));
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 3" }));
    await userEvent.click(screen.getByRole("button", { name: "Pivoter la page 3" }));
    expect(thumbs()).toEqual(["p2r180", "p1r0", "p3r0"]);
    await userEvent.click(screen.getByRole("button", { name: "Supprimer la page 1" }));
    expect(thumbs()).toEqual(["p2r180", "p3r0"]);
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/pages", { method: "POST", json: { order: [2, 3], rotate: { 2: 180 } } });
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(true));
  });

  it("on ne peut pas supprimer la dernière page", async () => {
    render(<StepPages docId="d1" pageCount={2} pdf={null} onDone={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Supprimer la page 1" }));
    expect(screen.getByRole("button", { name: "Supprimer la page 2" })).toBeDisabled();
  });
});
