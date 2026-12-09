import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { PasswordForm } from "./PasswordForm";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: vi.fn() }));

beforeEach(() => { api.mockReset(); replace.mockReset(); });

async function submit(pw: string, confirm: string) {
  render(<PasswordForm token="tok" title="Nouveau mot de passe" />);
  await userEvent.type(screen.getByLabelText("Nouveau mot de passe"), pw);
  await userEvent.type(screen.getByLabelText("Confirmez le mot de passe"), confirm);
  await userEvent.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));
}

describe("PasswordForm", () => {
  it("refuse deux mots de passe différents sans appeler l'API", async () => {
    await submit("motdepasse1", "motdepasse2");
    expect(screen.getByRole("alert")).toHaveTextContent("Les deux mots de passe ne correspondent pas.");
    expect(api).not.toHaveBeenCalled();
  });
  it("enregistre puis renvoie vers la connexion", async () => {
    api.mockResolvedValue(undefined);
    await submit("motdepasse1", "motdepasse1");
    expect(api).toHaveBeenCalledWith("/api/auth/set-password", { method: "POST", json: { token: "tok", password: "motdepasse1" } });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/connexion"));
  });
  it("lien expiré : message et nouveau lien", async () => {
    api.mockRejectedValue(new ApiError(400, "Lien expiré"));
    await submit("motdepasse1", "motdepasse1");
    expect(await screen.findByRole("alert")).toHaveTextContent("Lien expiré");
    expect(screen.getByRole("link", { name: "Demander un nouveau lien" })).toHaveAttribute("href", "/connexion");
  });
});
