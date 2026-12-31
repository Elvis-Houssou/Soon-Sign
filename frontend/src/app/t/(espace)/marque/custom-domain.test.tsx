import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { DomainState } from "@/lib/types";
import { CustomDomain } from "./CustomDomain";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: vi.fn() }));

const URL = "/api/branding/domain", host = "signe.emetis.com";
const st = (o: Partial<DomainState> = {}): DomainState => ({ available: true, open: true, domain: null, status: "none",
  platform_host: "emetis.soonsign.ci", suggestion: host, record: null, ...o });
const record = { type: "CNAME", name: "signe", value: "clients.soonsign.ci" };

beforeEach(() => api.mockReset());

describe("adresse personnalisée", () => {
  it("adresse proposée, une ligne à ajouter, vérification, puis retrait confirmé", async () => {
    api.mockResolvedValueOnce(st()).mockResolvedValueOnce(st({ domain: host, status: "pending", record }))
      .mockResolvedValueOnce(st({ domain: host, status: "active", record })).mockResolvedValueOnce(st());
    render(<CustomDomain appName="Emetis Sign" />);
    expect(await screen.findByLabelText("Quelle adresse voulez-vous ?")).toHaveValue(host);
    await userEvent.click(screen.getByRole("button", { name: "Utiliser cette adresse" }));
    expect(api).toHaveBeenLastCalledWith(URL, { method: "POST", json: { domain: host } });
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText: write }, configurable: true });
    await userEvent.click(await screen.findByRole("button", { name: "Copier : valeur de la ligne 1" }));
    expect(write).toHaveBeenLastCalledWith("clients.soonsign.ci");
    await userEvent.click(screen.getByRole("button", { name: "Copier le message pour l'informaticien" }));
    expect(write.mock.lastCall![0]).toMatch(/zone DNS de emetis\.com[\s\S]*Type : CNAME\nNom : signe\nValeur : clients\.soonsign\.ci/);
    await userEvent.click(screen.getByRole("button", { name: "Vérifier maintenant" }));
    expect(await screen.findByText(/a sa propre adresse/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retirer cette adresse" }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/ne s'ouvriront plus/)).toBeInTheDocument();
    await userEvent.click(dialog.getByRole("button", { name: "Retirer" }));
    expect(api).toHaveBeenLastCalledWith(URL, { method: "DELETE", json: undefined });
  });

  it("plan Starter, ou option pas encore ouverte : pas de champ", async () => {
    for (const [o, text] of [[{ available: false }, /Inclus dans Business/], [{ open: false }, /Bientôt disponible/]] as const) {
      api.mockResolvedValueOnce(st(o));
      const { unmount } = render(<CustomDomain appName="Emetis Sign" />);
      expect(await screen.findByText(text)).toBeInTheDocument();
      expect(screen.queryByRole("textbox")).toBeNull();
      unmount();
    }
  });

  it("refus du backend affiché", async () => {
    api.mockResolvedValueOnce(st({ suggestion: null })).mockRejectedValueOnce(new ApiError(422, "Ajoutez un mot devant"));
    render(<CustomDomain appName="Emetis Sign" />);
    await userEvent.type(await screen.findByLabelText("Quelle adresse voulez-vous ?"), "emetis.com");
    await userEvent.click(screen.getByRole("button", { name: "Utiliser cette adresse" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ajoutez un mot devant");
  });
});
