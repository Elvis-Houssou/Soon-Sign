import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { OrgEmailState } from "@/lib/types";
import { OrgEmail } from "./OrgEmail";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));

const st = (o: Partial<OrgEmailState> = {}): OrgEmailState => ({ available: true, email: null, sending: "none", staff: false, platform_email: "noreply@soonsign.com", records: [], ...o });
const records = [{ type: "MX", name: "send", value: "feedback.exemple", priority: 10, status: "pending" }];
const own = { email: "contact@cabinet-kone.ci" };

beforeEach(() => { api.mockReset(); toast.mockReset(); });

describe("email de l'organisation", () => {
  it("un seul champ suffit, puis l'envoi est proposé en option", async () => {
    api.mockResolvedValueOnce(st()).mockResolvedValueOnce(st({ ...own, sending: "off" }))
      .mockResolvedValueOnce(st({ ...own, sending: "pending", records })).mockResolvedValueOnce(st({ ...own, sending: "active" }));
    render(<OrgEmail appName="Koné Sign" />);
    await userEvent.type(await screen.findByLabelText("Adresse email de l'entreprise"), own.email);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer l'email" }));
    expect(api).toHaveBeenLastCalledWith("/api/branding/email", { method: "PUT", json: { ...own, staff: false } });
    await userEvent.click(await screen.findByRole("button", { name: "Afficher les lignes" }));
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText: write }, configurable: true });
    await userEvent.click(await screen.findByRole("button", { name: "Copier le message pour l'informaticien" }));
    expect(write.mock.calls[0][0]).toMatch(/cabinet-kone\.ci[\s\S]*Type : MX\nNom : send\nValeur : feedback\.exemple\nPriorité : 10/);
    await userEvent.click(screen.getByRole("button", { name: "Vérifier maintenant" }));
    expect(await screen.findByText("Autorisé")).toBeInTheDocument();
  });

  it("plan Starter : pas de champ, l'offre est indiquée", async () => {
    api.mockResolvedValue(st({ available: false }));
    render(<OrgEmail appName="Koné Sign" />);
    expect(await screen.findByText(/Inclus dans Business et Entreprise/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Adresse email de l'entreprise")).toBeNull();
  });

  it("adresse Gmail : réponses seulement, rien à configurer", async () => {
    api.mockResolvedValue(st({ email: "kone@gmail.com", sending: "public" }));
    render(<OrgEmail appName="Koné Sign" />);
    expect(await screen.findByText(/kone@gmail.com peut recevoir les réponses, mais pas envoyer/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Afficher les lignes" })).toBeNull();
  });

  it("choisir l'adresse de chaque employé", async () => {
    api.mockResolvedValueOnce(st({ ...own, sending: "active" })).mockResolvedValueOnce(st({ ...own, sending: "active", staff: true }));
    render(<OrgEmail appName="Koné Sign" />);
    expect((await screen.findByText("Vos emails partent de")).nextSibling).toHaveTextContent(own.email);
    await userEvent.click(screen.getByRole("radio", { name: /L'adresse de chaque employé/ }));
    expect(api).toHaveBeenLastCalledWith("/api/branding/email", { method: "PUT", json: { ...own, staff: true } });
    await waitFor(() => expect(screen.getByText("Vos emails partent de").nextSibling).toHaveTextContent("chaque employé en @cabinet-kone.ci"));
    expect(screen.getByText("Les réponses arrivent à").nextSibling).toHaveTextContent("l'employé qui a envoyé le document");
  });

  it("refus du backend affiché", async () => {
    api.mockResolvedValueOnce(st()).mockRejectedValueOnce(new ApiError(422, "Adresse email invalide"));
    render(<OrgEmail appName="Koné Sign" />);
    await userEvent.type(await screen.findByLabelText("Adresse email de l'entreprise"), "a@b.c");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer l'email" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Adresse email invalide"));
  });
});
