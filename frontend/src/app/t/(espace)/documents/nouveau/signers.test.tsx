import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { emptyDraft } from "./draft";
import { StepSigners } from "./StepSigners";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
beforeEach(() => { api.mockReset(); api.mockResolvedValue([{ id: "u2", full_name: "Marie Konan" }]); });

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
    expect(screen.getByText(/prouve qui il est avant d.ouvrir le document/)).toBeInTheDocument();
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

  it("lien WhatsApp : téléphone obligatoire, email facultatif", async () => {
    const onNext = setup();
    const r = within(rows()[0]);
    await userEvent.type(r.getByLabelText("Nom"), "Awa");
    await userEvent.selectOptions(r.getByLabelText("Envoi"), "Lien (WhatsApp)");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Indiquez le numéro de téléphone de Awa pour lui envoyer le lien");
    await userEvent.type(r.getByLabelText("Téléphone WhatsApp"), "12");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Numéro de téléphone invalide : 12");
    await userEvent.clear(r.getByLabelText("Téléphone WhatsApp"));
    await userEvent.type(r.getByLabelText("Téléphone WhatsApp"), "+225 07 01 02 03 04");
    await next();
    expect(onNext.mock.calls[0][0].signers[0]).toMatchObject({ channel: "link", email: "", phone: "+225 07 01 02 03 04" });
  });

  it("mode et collègues en suivi", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    expect(screen.getByRole("radio", { name: /Lu et approuvé/ })).toHaveAttribute("aria-checked", "true");
    await userEvent.click(screen.getByRole("radio", { name: /Accusé de réception/ }));
    await userEvent.click(await screen.findByText("Mettre des collègues en suivi (facultatif)"));
    await userEvent.click(screen.getByLabelText("Marie Konan"));
    await next();
    expect(onNext.mock.calls[0][0]).toMatchObject({ mode: "receipt", watchers: ["u2"] });
  });
});
