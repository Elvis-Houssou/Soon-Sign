import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { BrandPage } from "./BrandPage";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

const tenant = { app_name: "Les Métis Sign", color: "#0F6B4F", mono: "LM", logo_url: null };

beforeEach(() => { api.mockReset(); toast.mockReset(); refresh.mockReset(); answer(async () => ({ ...tenant })); });

const mail = { available: true, email: "contact@emetis.com", sending: "active", staff: false, platform_email: "noreply@soonsign.com", records: [] };
const dom = { available: true, open: true, domain: null, status: "none", platform_host: "emetis.soonsign.com", suggestion: "signe.emetis.com", record: null };
/** The page also reads the email and address settings; the tests only choose the other answers. */
function answer(brand: () => Promise<unknown>) {
  api.mockImplementation((path: string) => path === "/api/branding/email" ? Promise.resolve(mail) : path === "/api/branding/domain" ? Promise.resolve(dom) : brand());
}
const sent = () => api.mock.calls.filter(([p]) => p === "/api/branding" || p === "/api/branding/logo");

describe("marque", () => {
  it("le bouton d'enregistrement n'apparaît qu'avec une modification, et on peut l'annuler", async () => {
    render(<BrandPage tenant={tenant} />);
    expect(screen.queryByRole("button", { name: "Enregistrer la marque" })).toBeNull();
    await userEvent.type(screen.getByLabelText("Nom de la plateforme"), "s");
    await userEvent.click(screen.getByRole("tab", { name: "Emails" }));  // a look elsewhere loses nothing
    await userEvent.click(screen.getByRole("tab", { name: "Identité" }));
    expect(screen.getByRole("button", { name: "Enregistrer la marque" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
    expect(screen.getByLabelText("Nom de la plateforme")).toHaveValue("Les Métis Sign");
    expect(sent()).toHaveLength(0);
  });

  it("l'aperçu montre la vraie adresse d'envoi et l'adresse de l'espace", async () => {
    render(<BrandPage tenant={tenant} />);
    const preview = within(screen.getByLabelText("Aperçu en direct"));
    expect(await preview.findByText("contact@emetis.com")).toBeInTheDocument();
    expect(preview.getByText("emetis.soonsign.com")).toBeInTheDocument();
  });

  it("aperçu en direct, puis seuls les champs modifiés sont envoyés", async () => {
    render(<BrandPage tenant={tenant} />);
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
    answer(() => Promise.reject(new ApiError(422, "Couleur trop claire pour du texte blanc")));
    render(<BrandPage tenant={tenant} />);
    const hex = screen.getByLabelText("Code couleur");
    await userEvent.clear(hex);
    await userEvent.type(hex, "#F5C518");
    expect(screen.getByText(/Cette couleur est trop claire/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    const color = within(screen.getByRole("group", { name: "Couleur principale" }));
    expect(await color.findByRole("alert")).toHaveTextContent("Couleur trop claire pour du texte blanc");
    expect(refresh).not.toHaveBeenCalled();
  });

  it("nom trop court refusé", async () => {
    render(<BrandPage tenant={tenant} />);
    const name = screen.getByLabelText("Nom de la plateforme");
    await userEvent.clear(name);
    await userEvent.type(name, "L");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la marque" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Le nom doit comporter de 2 à 60 caractères");
    expect(sent()).toHaveLength(0);
  });

  it("logo envoyé en multipart", async () => {
    answer(async () => ({ ...tenant, logo_url: "/api/branding/logo/x.png" }));
    render(<BrandPage tenant={tenant} />);
    const file = new File(["<svg/>"], "logo.svg", { type: "image/svg+xml" });
    await userEvent.upload(screen.getByLabelText("Importer un logo"), file);
    const [path, init] = sent()[0];
    expect(path).toBe("/api/branding/logo");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Logo mis à jour"));
    expect(refresh).toHaveBeenCalled();
  });
});
