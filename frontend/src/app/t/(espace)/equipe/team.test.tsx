import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Team } from "./Team";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));

const team = [
  { id: "u1", email: "admin@x.ci", full_name: "Aïcha Kouassi", role: "admin", invited: false, status: "active" },
  { id: "u2", email: "awa@x.ci", full_name: "Awa Koné", role: "member", invited: true, status: "invited" },
  { id: "u3", email: "old@x.ci", full_name: "Ancien", role: "member", invited: false, status: "disabled" },
];

beforeEach(() => {
  api.mockReset(); toast.mockReset();
  api.mockImplementation(async (path: string, init?: { method?: string }) => (!init?.method && path === "/api/team" ? team : null));
});

const row = (name: string) => within(screen.getByText(name).closest("tr")!);

describe("équipe", () => {
  it("liste avec rôle et statut ; pas de « Retirer » sur soi", async () => {
    render(<Team meId="u1" />);
    await screen.findByText("Awa Koné");
    expect(row("Aïcha Kouassi").getByText("Actif")).toBeInTheDocument();
    expect(row("Aïcha Kouassi").getByText("Administrateur")).toBeInTheDocument();
    expect(row("Awa Koné").getByText("Invitation envoyée")).toBeInTheDocument();
    expect(row("Awa Koné").getByText("Membre")).toBeInTheDocument();
    expect(row("Ancien").getByText("Désactivé")).toBeInTheDocument();
    expect(row("Aïcha Kouassi").queryByRole("button", { name: /Retirer/ })).toBeNull();
    expect(row("Ancien").queryByRole("button", { name: /Retirer/ })).toBeNull();
  });

  it("inviter : une seule requête, toast", async () => {
    let done!: (v: unknown) => void;
    api.mockImplementation((path: string, init?: { method?: string }) => (init?.method ? new Promise((r) => (done = r)) : Promise.resolve(team)));
    render(<Team meId="u1" />);
    await userEvent.click(await screen.findByRole("button", { name: "Inviter" }));
    const dlg = within(screen.getByRole("dialog"));
    await userEvent.type(dlg.getByLabelText("Email"), "koffi@x.ci");
    await userEvent.type(dlg.getByLabelText("Nom complet"), "Koffi Yao");
    await userEvent.selectOptions(dlg.getByLabelText("Rôle"), "admin");
    await userEvent.dblClick(dlg.getByRole("button", { name: "Envoyer l'invitation" }));
    const posts = api.mock.calls.filter(([p]) => p === "/api/team/invite");
    expect(posts).toEqual([["/api/team/invite", { method: "POST", json: { email: "koffi@x.ci", full_name: "Koffi Yao", role: "admin" } }]]);
    done({});
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Invitation envoyée à koffi@x.ci"));
  });

  it("retirer un collaborateur", async () => {
    render(<Team meId="u1" />);
    await screen.findByText("Awa Koné");
    await userEvent.click(row("Awa Koné").getByRole("button", { name: "Retirer Awa Koné" }));
    const dlg = within(screen.getByRole("dialog"));
    expect(dlg.getByText("Awa Koné ne pourra plus se connecter. Ses documents restent dans le coffre-fort.")).toBeInTheDocument();
    await userEvent.click(dlg.getByRole("button", { name: "Retirer" }));
    expect(api).toHaveBeenCalledWith("/api/team/u2", { method: "DELETE" });
  });
});
