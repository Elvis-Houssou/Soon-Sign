import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { TrialForm } from "./TrialForm";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
beforeEach(() => api.mockReset());

describe("essai gratuit", () => {
  it("ouvre l'espace puis dit où regarder ; une erreur garde la saisie", async () => {
    api.mockRejectedValueOnce(new ApiError(422, "Numéro de téléphone invalide : 12")).mockResolvedValue({ email: "awa@kone.ci" });
    render(<TrialForm initial="starter" />);
    expect(screen.getByRole("radio", { name: /Starter/ })).toBeChecked();
    await userEvent.type(screen.getByLabelText("Nom de l'entreprise"), "Koné & Fils");
    await userEvent.type(screen.getByLabelText("Votre nom"), "Awa Koné");
    await userEvent.type(screen.getByLabelText("Email professionnel"), "awa@kone.ci");
    await userEvent.type(screen.getByLabelText("Téléphone"), "12");
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir mon espace" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Numéro de téléphone invalide : 12");
    await userEvent.type(screen.getByLabelText("Téléphone"), "345678");
    await userEvent.dblClick(screen.getByRole("button", { name: "Ouvrir mon espace" }));
    expect(await screen.findByText("Regardez vos emails")).toBeInTheDocument();
    expect(screen.getByText("awa@kone.ci")).toBeInTheDocument();
    expect(api).toHaveBeenCalledTimes(2);
    expect(api).toHaveBeenLastCalledWith("/api/trial", { method: "POST", json: {
      company: "Koné & Fils", full_name: "Awa Koné", email: "awa@kone.ci", phone: "12345678", plan: "starter" } });
  });

  it("Entreprise : demande de devis", async () => {
    render(<TrialForm initial="enterprise" />);
    expect(screen.getByRole("button", { name: "Demander un devis" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /Business/ }));
    expect(screen.getByRole("button", { name: "Ouvrir mon espace" })).toBeInTheDocument();
  });
});
