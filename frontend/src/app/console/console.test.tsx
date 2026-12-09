import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { Console } from "./(app)/Console";
import { slugify } from "./(app)/TenantForm";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

const tenants = [
  { id: "t1", slug: "lesmetis", name: "Les Métis", plan: "business", status: "active", users: 24, sent_this_month: 612, storage_bytes: null, trial_ends_at: null },
  { id: "t2", slug: "palmiers", name: "Clinique Les Palmiers", plan: "starter", status: "trial", users: 3, sent_this_month: 41, storage_bytes: null, trial_ends_at: "2027-01-08T00:00:00Z" },
  { id: "t3", slug: "tbl", name: "Transit Bassam", plan: "starter", status: "suspended", users: 2, sent_this_month: 0, storage_bytes: null, trial_ends_at: null },
];

beforeEach(() => {
  api.mockReset(); toast.mockReset();
  api.mockImplementation(async (path: string, init?: { method?: string }) => (!init?.method ? tenants : {}));
});

const row = (name: string) => within(screen.getByText(name).closest("tr")!);

describe("slugify", () => {
  it("minuscules, sans accents, tirets", () => {
    expect(slugify("Les Métis & Fils")).toBe("les-metis-fils");
    expect(slugify("  --Ça va ?--  ")).toBe("ca-va");
    expect(slugify("a".repeat(60))).toHaveLength(30);
  });
});

describe("console Soon", () => {
  it("tableau des entreprises", async () => {
    render(<Console domain="soonsign.ci" />);
    await screen.findByText("Les Métis");
    expect(row("Les Métis").getByText("lesmetis.soonsign.ci")).toBeInTheDocument();
    expect(row("Les Métis").getByText("Business")).toBeInTheDocument();
    expect(row("Les Métis").getByText("Actif")).toBeInTheDocument();
    expect(row("Clinique Les Palmiers").getByText(/Essai/)).toBeInTheDocument();
    expect(row("Transit Bassam").getByText("Suspendu")).toBeInTheDocument();
    expect(screen.getByText("3", { selector: "b" }).parentElement).toHaveTextContent("3 entreprises");
  });

  it("nouvelle entreprise : adresse déduite du nom, erreur puis succès", async () => {
    render(<Console domain="soonsign.ci" />);
    await userEvent.click(await screen.findByRole("button", { name: "Nouvelle entreprise" }));
    const dlg = within(screen.getByRole("dialog"));
    await userEvent.type(dlg.getByLabelText("Nom de l'entreprise"), "Les Métis & Fils");
    expect(dlg.getByLabelText("Adresse")).toHaveValue("les-metis-fils");
    await userEvent.type(dlg.getByLabelText("Email de l'administrateur"), "dg@metis.ci");
    await userEvent.type(dlg.getByLabelText("Nom de l'administrateur"), "Aïcha Kouassi");
    expect(dlg.getByLabelText("Période d'essai de 30 jours")).toBeChecked();
    api.mockImplementationOnce(async () => { throw new ApiError(409, "Cette adresse est déjà prise"); });
    await userEvent.click(dlg.getByRole("button", { name: "Créer l'espace" }));
    expect(await dlg.findByRole("alert")).toHaveTextContent("Cette adresse est déjà prise");
    await userEvent.clear(dlg.getByLabelText("Adresse"));
    await userEvent.type(dlg.getByLabelText("Adresse"), "metis-fils");
    await userEvent.click(dlg.getByRole("button", { name: "Créer l'espace" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants", { method: "POST", json: {
      name: "Les Métis & Fils", slug: "metis-fils", app_name: null, color: "#0E7490", plan: "business",
      admin_email: "dg@metis.ci", admin_name: "Aïcha Kouassi", trial: true } });
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Espace créé. Invitation envoyée à dg@metis.ci."));
  });

  it("gérer : suspendre, plan, conservation, invitation", async () => {
    render(<Console domain="soonsign.ci" />);
    await screen.findByText("Les Métis");
    await userEvent.click(row("Les Métis").getByRole("button", { name: "Gérer Les Métis" }));
    let dlg = within(screen.getByRole("dialog"));
    await userEvent.selectOptions(dlg.getByLabelText("Plan"), "enterprise");
    await userEvent.click(dlg.getByRole("button", { name: "Changer de plan" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { plan: "enterprise" } });
    const years = dlg.getByLabelText("Durée de conservation (années)");
    await userEvent.clear(years);
    await userEvent.type(years, "60");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer la durée" }));
    expect(dlg.getByRole("alert")).toHaveTextContent("Entre 10 et 50 ans");
    await userEvent.clear(years);
    await userEvent.type(years, "15");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer la durée" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { retention_years: 15 } });
    await userEvent.type(dlg.getByLabelText("Nouvel email (facultatif)"), "dg2@metis.ci");
    await userEvent.click(dlg.getByRole("button", { name: "Renvoyer l'invitation" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1/resend-invite", { method: "POST", json: { email: "dg2@metis.ci" } });
    await userEvent.click(dlg.getByRole("button", { name: "Suspendre" }));
    dlg = within(screen.getByRole("dialog"));
    expect(dlg.getByText(/Ses utilisateurs et signataires n'auront plus accès\./)).toBeInTheDocument();
    await userEvent.click(dlg.getByRole("button", { name: "Suspendre l'espace" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { status: "suspended" } });
  });

  it("réactiver un espace suspendu", async () => {
    render(<Console domain="soonsign.ci" />);
    await screen.findByText("Transit Bassam");
    await userEvent.click(row("Transit Bassam").getByRole("button", { name: "Gérer Transit Bassam" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Réactiver" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t3", { method: "PATCH", json: { status: "active" } });
  });
});
