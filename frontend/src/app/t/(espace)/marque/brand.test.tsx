import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { BrandForm } from "./BrandForm";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

const tenant = { app_name: "Les Métis Sign", color: "#0F6B4F", mono: "LM", logo_url: null };

beforeEach(() => { api.mockReset(); toast.mockReset(); refresh.mockReset(); api.mockResolvedValue({ ...tenant }); });

describe("marque", () => {
  it("enregistrer sans modification le dit au lieu de ne rien faire", async () => {
    render(<BrandForm tenant={tenant} />);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    expect(api).not.toHaveBeenCalled();
    expect(toast).toHaveBeenCalledWith("Aucune modification à enregistrer");
  });

  it("aperçu en direct, puis seuls les champs modifiés sont envoyés", async () => {
    render(<BrandForm tenant={tenant} />);
    const preview = screen.getByLabelText("Aperçu en direct");
    expect(preview.style.getPropertyValue("--brand")).toBe("#0F6B4F");
    await userEvent.click(screen.getByRole("button", { name: "Couleur #1B2FB3" }));
    expect(preview.style.getPropertyValue("--brand")).toBe("#1B2FB3");
    expect(screen.getByLabelText("Code couleur")).toHaveValue("#1B2FB3");
    const mono = screen.getByLabelText("Initiales");
    await userEvent.clear(mono);
    await userEvent.type(mono, "lms");
    expect(mono).toHaveValue("LMS");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    expect(api).toHaveBeenCalledWith("/api/branding", { method: "PATCH", json: { color: "#1B2FB3", mono: "LMS" } });
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("couleur trop claire : avertissement, et refus du backend sous le champ", async () => {
    api.mockRejectedValue(new ApiError(422, "Couleur trop claire pour du texte blanc"));
    render(<BrandForm tenant={tenant} />);
    const hex = screen.getByLabelText("Code couleur");
    await userEvent.clear(hex);
    await userEvent.type(hex, "#F5C518");
    expect(screen.getByText(/Cette couleur est trop claire/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    const color = within(screen.getByRole("group", { name: "Couleur principale" }));
    expect(await color.findByRole("alert")).toHaveTextContent("Couleur trop claire pour du texte blanc");
    expect(refresh).not.toHaveBeenCalled();
  });

  it("sans modification : rien n'est envoyé ; nom trop court refusé", async () => {
    render(<BrandForm tenant={tenant} />);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    expect(api).not.toHaveBeenCalled();
    const name = screen.getByLabelText("Nom de la plateforme");
    await userEvent.clear(name);
    await userEvent.type(name, "L");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Le nom doit comporter de 2 à 60 caractères");
    expect(api).not.toHaveBeenCalled();
  });

  it("logo envoyé en multipart", async () => {
    api.mockResolvedValue({ ...tenant, logo_url: "/api/branding/logo/x.png" });
    render(<BrandForm tenant={tenant} />);
    const file = new File(["<svg/>"], "logo.svg", { type: "image/svg+xml" });
    await userEvent.upload(screen.getByLabelText("Importer un logo"), file);
    const [path, init] = api.mock.calls[0];
    expect(path).toBe("/api/branding/logo");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Logo mis à jour"));
    expect(refresh).toHaveBeenCalled();
  });
});
