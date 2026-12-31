import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { canText, emptyDraft, type Phones } from "./draft";
import { StepSigners } from "./StepSigners";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
beforeEach(() => { api.mockReset(); api.mockResolvedValue([{ id: "u2", full_name: "Marie Konan" }]); });

const setup = (sms: Phones["sms"] = "off", whatsapp: Phones["whatsapp"] = "off") => {
  const onNext = vi.fn();
  render(<StepSigners phones={{ sms, whatsapp }} initial={emptyDraft()} onBack={vi.fn()} onNext={onNext} />);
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
  it("code par SMS : un mobile est demandé à chaque signataire", async () => {
    const onNext = setup("ready");
    await fill(0, "Awa", "awa@x.ci");
    await userEvent.click(screen.getByRole("radio", { name: /Code par SMS/ }));
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Indiquez le numéro de mobile de Awa");
    await userEvent.type(within(rows()[0]).getByLabelText("Mobile, pour le code"), "07 01 02 03 04");
    await next();
    expect(onNext).toHaveBeenCalledWith(expect.objectContaining({ verify: "sms", phone_via: "sms" }));
  });

  it("code par SMS : visible mais bloqué avec Starter, absent sans fournisseur", () => {
    setup("plan");
    expect(screen.getByRole("radio", { name: "Code par SMS" })).toBeDisabled();
    expect(screen.getByText(/Code par SMS : inclus dans Business/)).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "Code par WhatsApp" })).toBeNull();
  });

  it("numéros joignables par SMS, comme le serveur", () => {
    for (const n of ["07 01 02 03 04", "+225 05-01-02-03-04", "00225 0101020304", "+33 6 12 34 56 78", "0033612345678"]) expect(canText(n)).toBe(true);
    for (const n of ["", "27 22 00 00 00", "+225 27 22 00 00 00", "06 12 34 56 78", "33612345678"]) expect(canText(n)).toBe(false);
  });

  it("une ligne au départ, on en ajoute, on en retire", async () => {
    setup();
    expect(rows()).toHaveLength(1);
    expect(within(rows()[0]).getByLabelText("Téléphone (facultatif)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un signataire" }));
    expect(rows()).toHaveLength(2);
    await userEvent.click(within(rows()[1]).getByRole("button", { name: /^Retirer/ }));
    expect(rows()).toHaveLength(1);
  });

  it("au moins un signataire", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    await userEvent.click(within(rows()[0]).getByRole("radio", { name: "Reçoit une copie" }));
    expect(within(rows()[0]).queryByRole("checkbox")).toBeNull(); // a copy always goes by email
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

  it("ordre de la liste, chacun son tour ou tous ensemble", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    expect(screen.queryByRole("switch")).toBeNull(); // no order to choose for one signer
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un signataire" }));
    await fill(1, "Koffi", "koffi@x.ci");
    await userEvent.click(screen.getByRole("button", { name: "Monter Koffi" }));
    expect(screen.getByRole("status")).toHaveTextContent("Koffi est maintenant en position 1");
    await userEvent.click(screen.getByRole("switch", { name: /Signer chacun son tour/ }));
    await userEvent.click(screen.getByRole("radio", { name: "Aucune" }));
    await next();
    const d = onNext.mock.calls[0][0];
    expect(d.signers.map((s: { full_name: string }) => s.full_name)).toEqual(["Koffi", "Awa"]);
    expect(d).toMatchObject({ sequential: false, verify: "none", phone_via: null });
  });

  it("par WhatsApp seulement : téléphone obligatoire, email facultatif", async () => {
    const onNext = setup();
    const r = within(rows()[0]);
    await userEvent.type(r.getByLabelText("Nom"), "Awa");
    await userEvent.click(r.getByRole("checkbox", { name: "Par WhatsApp" }));
    await userEvent.click(r.getByRole("checkbox", { name: "Par email" }));
    await userEvent.click(r.getByRole("checkbox", { name: "Par WhatsApp" })); // the last way cannot be removed
    expect(r.getByRole("checkbox", { name: "Par WhatsApp" })).toBeChecked();
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Indiquez le numéro WhatsApp de Awa");
    await userEvent.type(r.getByLabelText("Numéro WhatsApp"), "12");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Numéro de téléphone invalide : 12");
    await userEvent.clear(r.getByLabelText("Numéro WhatsApp"));
    await userEvent.type(r.getByLabelText("Numéro WhatsApp"), "+225 07 01 02 03 04");
    await next();
    expect(onNext.mock.calls[0][0].signers[0]).toMatchObject({ channel: "link", email: "", phone: "+225 07 01 02 03 04" });
  });

  it("par email et WhatsApp à la fois : les deux sont vérifiés", async () => {
    const onNext = setup("ready", "ready");
    await fill(0, "Awa", "awa@x.ci");
    await userEvent.click(within(rows()[0]).getByRole("checkbox", { name: "Par WhatsApp" }));
    expect(screen.queryByRole("radio", { name: "Code par email" })).toBeNull();
    expect(screen.getByRole("radio", { name: "Email et WhatsApp" })).toBeChecked();
    await userEvent.type(within(rows()[0]).getByLabelText("Numéro WhatsApp"), "27 22 00 00 00");
    await next();
    expect(screen.getByRole("alert")).toHaveTextContent("Indiquez le numéro de mobile de Awa");
    await userEvent.clear(within(rows()[0]).getByLabelText("Numéro WhatsApp"));
    await userEvent.type(within(rows()[0]).getByLabelText("Numéro WhatsApp"), "0701020304");
    await userEvent.click(screen.getByRole("radio", { name: "Email et SMS" }));
    await next();
    expect(onNext.mock.calls[0][0]).toMatchObject({ verify: "sms", phone_via: "sms", signers: [{ channel: "both" }] });
  });

  it("mode et collègues en suivi", async () => {
    const onNext = setup();
    await fill(0, "Awa", "awa@x.ci");
    expect(screen.getByRole("radio", { name: /Lu et approuvé/ })).toBeChecked();
    await userEvent.click(screen.getByRole("radio", { name: /Accusé de réception/ }));
    await userEvent.click(await screen.findByLabelText("Marie Konan"));
    await next();
    expect(onNext.mock.calls[0][0]).toMatchObject({ mode: "receipt", watchers: ["u2"] });
  });
});
