import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Dashboard, minutes } from "./Dashboard";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));

const doc = (over = {}) => ({ id: "d1", ref: "SS-2026-0001", title: "Contrat de prestation 2027", status: "sent",
  signers_done: 1, signers_total: 2, updated_at: "2026-12-09T14:05:00Z", watching: false,
  signers: [{ full_name: "Awa", status: "signed", opened_at: "2026-12-09T10:00:00Z", signed_at: "2026-12-09T10:05:00Z" },
    { full_name: "Koffi", status: "opened", opened_at: "2026-12-09T13:00:00Z", signed_at: null }], ...over });

function route(lists: Record<string, unknown> = {}) {
  api.mockImplementation(async (path: string) => {
    if (path === "/api/documents/stats") return { pending: 12, completed_this_month: 48, avg_sign_minutes: 135 };
    return lists[path] ?? { total: 1, items: [doc()] };
  });
}

beforeEach(() => { api.mockReset(); push.mockReset(); });

describe("tableau de bord", () => {
  it("délai moyen lisible", () => {
    expect(minutes(45)).toBe("45 min");
    expect(minutes(135)).toBe("2 h 15");
    expect(minutes(120)).toBe("2 h");
    expect(minutes(null)).toBe("—");
  });

  it("chiffres, salutation et ligne de document", async () => {
    route();
    render(<Dashboard firstName="Aïcha" />);
    expect(screen.getByRole("heading", { name: "Bonjour Aïcha" })).toBeInTheDocument();
    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getByText("48")).toBeInTheDocument();
    expect(screen.getByText("2 h 15")).toBeInTheDocument();
    const row = (await screen.findByText("Contrat de prestation 2027")).closest("tr")!;
    expect(within(row).getByText("Signé partiellement")).toHaveClass("badge", "b-partiel");
    expect(within(row).getByText("1 sur 2")).toBeInTheDocument();
    expect(within(row).getByText("SS-2026-0001")).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: "Contrat de prestation 2027" })).toHaveAttribute("href", "/documents/d1");
    await userEvent.click(within(row).getByText("1 sur 2"));
    expect(push).toHaveBeenCalledWith("/documents/d1");
  });

  it("onglets et recherche", async () => {
    route();
    render(<Dashboard firstName="Aïcha" />);
    await screen.findByText("Contrat de prestation 2027");
    await userEvent.click(screen.getByRole("tab", { name: "En attente" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/documents?status=sent&page=1"));
    await userEvent.click(screen.getByRole("tab", { name: "Terminés" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/documents?status=completed&page=1"));
    await userEvent.click(screen.getByRole("tab", { name: "Brouillons" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/documents?status=draft&page=1"));
    await userEvent.click(screen.getByRole("tab", { name: "Tous" }));
    await userEvent.type(screen.getByRole("searchbox", { name: "Rechercher" }), "bail");
    await waitFor(() => expect(api).toHaveBeenCalledWith("/api/documents?q=bail&page=1"), { timeout: 2000 });
  });

  it("liste vide : invitation à créer", async () => {
    route({ "/api/documents?page=1": { total: 0, items: [] } });
    render(<Dashboard firstName="Aïcha" />);
    expect(await screen.findByText("Aucun document pour l'instant.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Nouveau document/ }).at(-1)).toHaveAttribute("href", "/documents/nouveau");
  });

  it("charger plus quand il reste des documents", async () => {
    const page1 = { total: 21, items: Array.from({ length: 20 }, (_, i) => doc({ id: `d${i}`, title: `Doc ${i}` })) };
    route({ "/api/documents?page=1": page1, "/api/documents?page=2": { total: 21, items: [doc({ id: "d20", title: "Doc 20" })] } });
    render(<Dashboard firstName="Aïcha" />);
    await screen.findByText("Doc 0");
    await act(() => userEvent.click(screen.getByRole("button", { name: "Charger plus" })));
    expect(await screen.findByText("Doc 20")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
  });

  it("pastilles par signataire, filtres de suivi, pas de relance pour un collègue en suivi", async () => {
    route({ "/api/documents?filter=watching&page=1": { total: 1, items: [doc({ watching: true })] } });
    render(<Dashboard firstName="Aïcha" />);
    expect(await screen.findByText(/Koffi : vu le .*, pas encore signé/)).toBeInTheDocument();
    expect(screen.getByText(/Awa : signé le/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Relancer" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Ouverts, non signés" }));
    expect(api).toHaveBeenCalledWith("/api/documents?filter=opened_unsigned&page=1");
    await userEvent.click(screen.getByRole("tab", { name: "Je suis en suivi" }));
    expect(await screen.findByText("En suivi")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Relancer" })).toBeNull();
  });
});
