import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { buildTree } from "./FolderTree";
import { Vault } from "./Vault";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace, push: vi.fn() }) }));
const row = { id: "d1", title: "Bail", folder_id: null, watching: false };
vi.mock("@/components/DocumentTable", () => ({
  DocumentTable: ({ query, rowAction }: { query: object; rowAction: (d: object) => React.ReactNode }) =>
    <><pre data-testid="query">{JSON.stringify(query)}</pre>{rowAction(row)}</>,
}));

const folders = [
  { id: "f2", name: "Fournisseurs", parent_id: null, count: 0 },
  { id: "f1", name: "Contrats", parent_id: null, count: 2 },
  { id: "f3", name: "Ébauches", parent_id: "f1", count: 1 },
];
const query = () => JSON.parse(screen.getByTestId("query").textContent!);
const tree = () => within(screen.getByRole("navigation", { name: "Dossiers" }));

beforeEach(() => {
  api.mockReset(); toast.mockReset(); replace.mockReset();
  api.mockImplementation(async (path: string, init?: { method?: string }) => (!init?.method && path === "/api/folders" ? folders : null));
});

describe("buildTree", () => {
  it("imbrique par parent et trie en français", () => {
    const t = buildTree(folders);
    expect(t.map((n) => n.name)).toEqual(["Contrats", "Fournisseurs"]);
    expect(t[0].children.map((n) => n.name)).toEqual(["Ébauches"]);
  });
});

describe("coffre-fort", () => {
  it("dossiers, corbeille, export et adresse", async () => {
    render(<Vault dossier={null} vue={null} />);
    expect(query()).toEqual({});
    expect(screen.queryByRole("link", { name: "Exporter" })).toBeNull();
    await userEvent.click(await tree().findByRole("button", { name: /^Contrats/ }));
    expect(query()).toEqual({ folder_id: "f1" });
    expect(replace).toHaveBeenLastCalledWith("/coffre-fort?dossier=f1", { scroll: false });
    const exp = screen.getByRole("link", { name: "Exporter" });
    expect(exp).toHaveAttribute("href", "/api/folders/f1/export");
    expect(exp).toHaveAttribute("download");
    await userEvent.click(tree().getByRole("button", { name: "Corbeille" }));
    expect(query()).toEqual({ status: "trash" });
    expect(screen.getByText(/Les documents restent 30 jours dans la corbeille/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Restaurer" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/restore", { method: "POST" });
    expect(screen.queryByRole("link", { name: "Exporter" })).toBeNull();
    expect(replace).toHaveBeenLastCalledWith("/coffre-fort?vue=corbeille", { scroll: false });
    await userEvent.click(tree().getByRole("button", { name: "Tous les documents" }));
    expect(replace).toHaveBeenLastCalledWith("/coffre-fort", { scroll: false });
  });

  it("reprend la sélection de l'adresse ; recherche", async () => {
    render(<Vault dossier="f3" vue={null} />);
    expect(query()).toEqual({ folder_id: "f3" });
    expect(await screen.findByText("Ébauches", { selector: "b" })).toBeInTheDocument();
    const crumbs = within(screen.getByRole("navigation", { name: "Emplacement" }));
    await userEvent.click(crumbs.getByRole("button", { name: "Contrats" }));
    expect(query()).toEqual({ folder_id: "f1" });
    await userEvent.click(within(screen.getByRole("list", { name: "Sous-dossiers" })).getByRole("button", { name: /Ébauches/ }));
    expect(query()).toEqual({ folder_id: "f3" });
    await userEvent.type(screen.getByLabelText("Rechercher"), "bail");
    await waitFor(() => expect(query()).toEqual({ folder_id: "f3", q: "bail" }));
  });

  it("nouveau dossier dans le dossier choisi, renommer, supprimer", async () => {
    render(<Vault dossier="f1" vue={null} />);
    await tree().findByRole("button", { name: /^Contrats/ });
    await userEvent.click(screen.getByRole("button", { name: "Nouveau sous-dossier" }));
    let dlg = within(screen.getByRole("dialog"));
    await userEvent.type(dlg.getByLabelText("Nom du dossier"), "Clients 2027");
    await userEvent.click(dlg.getByRole("button", { name: "Créer" }));
    expect(api).toHaveBeenCalledWith("/api/folders", { method: "POST", json: { name: "Clients 2027", parent_id: "f1" } });

    await userEvent.click(screen.getByRole("button", { name: "Renommer" }));
    dlg = within(screen.getByRole("dialog"));
    const name = dlg.getByLabelText("Nom du dossier");
    expect(name).toHaveValue("Contrats");
    await userEvent.clear(name);
    await userEvent.type(name, "Contrats clients");
    await userEvent.click(dlg.getByRole("button", { name: "Renommer" }));
    expect(api).toHaveBeenCalledWith("/api/folders/f1", { method: "PATCH", json: { name: "Contrats clients" } });

    api.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (init?.method === "DELETE") throw new ApiError(409, "Ce dossier n'est pas vide.");
      return path === "/api/folders" ? folders : null;
    });
    await userEvent.click(screen.getByRole("button", { name: "Supprimer" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Supprimer" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Ce dossier n'est pas vide."));
    expect(query()).toEqual({ folder_id: "f1" });
  });

  it("classe un document dans un dossier", async () => {
    render(<Vault dossier={null} vue={null} />);
    await tree().findByRole("button", { name: /Contrats/ });
    await userEvent.click(screen.getByRole("button", { name: "Classer" }));
    const dlg = within(screen.getByRole("dialog"));
    expect(dlg.getByRole("button", { name: "Classer ici" })).toBeDisabled();
    await userEvent.click(await dlg.findByRole("radio", { name: "Ébauches" }));
    await userEvent.click(dlg.getByRole("button", { name: "Classer ici" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1", { method: "PATCH", json: { folder_id: "f3" } });
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Document classé"));
  });
});
