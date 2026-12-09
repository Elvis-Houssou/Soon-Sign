import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { LoginForm } from "./LoginForm";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, refresh: vi.fn() }) }));
const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));

beforeEach(() => { api.mockReset(); replace.mockReset(); });

async function fill() {
  await userEvent.type(screen.getByLabelText("Email professionnel"), "a@b.ci");
  await userEvent.type(screen.getByLabelText("Mot de passe"), "motdepasse1");
}

describe("LoginForm", () => {
  it("connecte puis revient à la page demandée", async () => {
    api.mockResolvedValue(undefined);
    render(<LoginForm suite="/coffre-fort?dossier=1" />);
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    expect(api).toHaveBeenCalledWith("/api/auth/login", { method: "POST", json: { email: "a@b.ci", password: "motdepasse1" } });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/coffre-fort?dossier=1"));
  });
  it("ignore une destination externe", async () => {
    api.mockResolvedValue(undefined);
    render(<LoginForm suite="//evil.com" />);
    await fill();
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });
  it("affiche l'erreur du backend et bloque le double envoi", async () => {
    let fail!: (e: unknown) => void;
    api.mockReturnValue(new Promise((_, r) => (fail = r)));
    render(<LoginForm suite={null} />);
    await fill();
    const btn = screen.getByRole("button", { name: "Se connecter" });
    await userEvent.click(btn);
    expect(btn).toBeDisabled();
    await userEvent.click(btn);
    expect(api).toHaveBeenCalledTimes(1);
    fail(new ApiError(401, "Email ou mot de passe incorrect"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email ou mot de passe incorrect");
  });
  it("mot de passe oublié : message neutre", async () => {
    api.mockResolvedValue(undefined);
    render(<LoginForm suite={null} />);
    await userEvent.click(screen.getByRole("button", { name: "Mot de passe oublié ?" }));
    await userEvent.type(screen.getByLabelText("Email professionnel"), "x@b.ci");
    await userEvent.click(screen.getByRole("button", { name: "Recevoir un lien" }));
    expect(api).toHaveBeenCalledWith("/api/auth/forgot", { method: "POST", json: { email: "x@b.ci" } });
    expect(await screen.findByText("Si un compte existe pour cette adresse, un email vient d'être envoyé.")).toBeInTheDocument();
  });
});
