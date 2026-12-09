import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { emptyDraft } from "./draft";
import { StepSigners } from "./StepSigners";

const setup = () => {
  const onNext = vi.fn();
  render(<StepSigners initial={emptyDraft()} onBack={vi.fn()} onNext={onNext} />);
  return onNext;
};
const rows = () => screen.getAllByRole("group", { name: /Destinataire/ });
async function fill(i: number, name: string, email: string) {
  const r = within(rows()[i]);
  await userEvent.type(r.getByLabelText("Nom"), name);
  await userEvent.type(r.getByLabelText("Email"), email);
}
const next = () => userEvent.click(screen.getByRole("button", { name: "Continuer" }));

describe("étape signataires", () => {
  it("une ligne au départ, on en ajoute, on en retire", async () => {
    setup();
    expect(rows()).toHaveLength(1);
    expect(within(rows()[0]).getByLabelText("Téléphone (facultatif)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un signataire" }));
    expect(rows()).toHaveLength(2);
    await userEvent.click(within(rows()[1]).getByRole("button", { name: "Retirer" }));
    expect(rows()).toHaveLength(1);
  });

  it("au moins un signataire", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    await userEvent.selectOptions(within(rows()[0]).getByLabelText("Rôle"), "Reçoit une copie");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Ajoutez au moins un signataire.");
    expect(onNext).not.toHaveBeenCalled();
  });

  it("email invalide puis emails en double", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Adresse email invalide : awa@x");
    await userEvent.type(within(rows()[0]).getByLabelText("Email"), ".ci");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un signataire" }));
    await fill(1, "Koffi", "AWA@x.ci");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Chaque destinataire doit avoir une adresse email différente");
    expect(onNext).not.toHaveBeenCalled();
  });

  it("ordre réglable seulement « Dans l'ordre » ; options transmises", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un signataire" }));
    await fill(1, "Koffi", "koffi@x.ci");
    expect(screen.getByRole("button", { name: "Avancée" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Code envoyé par email au signataire/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Monter Koffi" }));
    await userEvent.click(screen.getByRole("button", { name: "Tous en même temps" }));
    expect(screen.queryByRole("button", { name: /Monter/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Simple" }));
    await next();
    const d = onNext.mock.calls[0][0];
    expect(d.signers.map((s: { full_name: string }) => s.full_name)).toEqual(["Koffi", "Awa"]);
    expect(d.sequential).toBe(false);
    expect(d.signature_level).toBe("simple");
  });
});
