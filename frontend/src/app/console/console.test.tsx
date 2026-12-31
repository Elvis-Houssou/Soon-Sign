import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { Console } from "./(app)/Console";
import { slugify } from "./(app)/TenantForm";
import { simulate, type Finance, type Price } from "./(app)/types";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

const base = { trial_ends_at: null, created_at: "2026-10-01T09:00:00Z", retention_years: 10, paid_until: null, monthly_price: null, free: false,
  last_activity: null, never_activated: false, contact_email: "dg@x.ci", contact_phone: null, from_site: false };
const day = (n: number) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
const tenants = [
  { ...base, id: "t1", slug: "lesmetis", name: "Les Métis", plan: "business", status: "active", users: 24, sent_this_month: 612, billing: "late", price: 75000, paid_until: day(-12) },
  { ...base, id: "t2", slug: "palmiers", name: "Clinique Les Palmiers", plan: "starter", status: "trial", users: 3, sent_this_month: 41, billing: "trial", price: 25000, trial_ends_at: `${day(3)}T00:00:00Z` },
  { ...base, id: "t3", slug: "tbl", name: "Transit Bassam", plan: "starter", status: "suspended", users: 2, sent_this_month: 0, billing: "suspended", price: 25000 },
];
const payments = [
  { id: "p2", tenant_id: "t1", tenant_name: "Les Métis", amount: 75000, method: "mobile_money", reference: "OM-42", paid_on: day(0), months: 1, covers_from: day(-42), covers_until: day(-12) },
  { id: "p1", tenant_id: "t1", tenant_name: "Les Métis", amount: 75000, method: "cash", reference: "", paid_on: day(0), months: 1, covers_from: day(-73), covers_until: day(-43) },
];

const price = (id: string, over: Partial<Price> = {}): Price => ({ id, name: id, group: "Hébergement", role: "Rôle", source: "source", checked: true, drives: null, unit: "",
  active: true, currency: "XOF", fixed: 6000, unit_price: 0, included: 0, fixed_xof: 6000, unit_xof: 0, ...over });
const prices = [price("hetzner", { name: "Hetzner" }),
  price("resend", { name: "Resend", group: "Messages", drives: "email", unit: "1 000 emails", currency: "USD", fixed: 10, unit_price: 1, included: 1000, fixed_xof: 6000, unit_xof: 0.6 }),
  price("orange", { name: "Orange", group: "Messages", drives: "sms", unit: "SMS", fixed: 0, unit_price: 10, fixed_xof: 0, unit_xof: 10 })];
const used = { document: 612, email: 2000, sms: 100, whatsapp: 0, storage: 0.022 };
const total = { revenue: 60000, cost: 13600, received: 75000, margin: 46400, estimated: true };
const finance: Finance = { month: `${day(0).slice(0, 7)}-01`, first_month: "2026-01-01", missing: ["hetzner"], usd: 600, prices, total,
  services: [{ id: "hetzner", used: null, estimate: 6000, invoiced: 6000, cost: 6000, missing: false }, { id: "resend", used: 2000, estimate: 6600, invoiced: null, cost: 6600, missing: false },
    { id: "orange", used: 100, estimate: 1000, invoiced: null, cost: 1000, missing: false }],
  tenants: [{ ...used, id: "t1", name: "Les Métis", plan: "business", free: false, open: true, over: true, quota: [500, 50], revenue: 60000, cost: 10600, margin: 49400, by_service: { hetzner: 3000, resend: 6600, orange: 1000 } },
    { ...used, document: 0, id: "t2", name: "Clinique Les Palmiers", plan: "starter", free: false, open: true, over: false, quota: [50, 5], revenue: 0, cost: 3000, margin: -3000, by_service: { hetzner: 3000 } }],
  history: [{ ...total, month: "2026-11-01", margin: -5000, revenue: 0, cost: 5000 }, { ...total, month: "2026-12-01" }],
  expenses: [{ id: "e1", service: "hetzner", month: `${day(0).slice(0, 7)}-01`, months: 1, amount: 6000, currency: "XOF", amount_xof: 6000, note: "F-1" }] };

beforeEach(() => {
  api.mockReset(); toast.mockReset();
  api.mockImplementation(async (path: string, init?: { method?: string }) => (init?.method ? {} : path.endsWith("/payments") ? payments : path.includes("/finance") ? finance : tenants));
  location.hash = "";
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
  it("vue d'ensemble : ce qui est reçu, attendu, et qui relancer", async () => {
    render(<Console domain="soonsign.com" />);
    const stat = async (label: RegExp) => (await screen.findByText(label)).parentElement;
    expect(await stat(/reçus ce mois-ci/)).toHaveTextContent(/150\s000 FCFA/);
    expect(await stat(/attendus par mois/)).toHaveTextContent(/75\s000 FCFA/);
    expect(await stat(/entreprises ouvertes, dont 1 à l'essai/)).toHaveTextContent("2");
    const todo = within(screen.getByRole("region", { name: "À suivre" })).getAllByRole("listitem");
    expect(todo.map((t) => t.textContent)).toEqual([expect.stringContaining("Les MétisPaiement en retard de 12 jours"), expect.stringContaining("Clinique Les PalmiersEssai terminé dans 3 jours")]);
  });

  it("vue d'ensemble : dépenses, bénéfice et factures oubliées", async () => {
    render(<Console domain="soonsign.com" />);
    expect((await screen.findByText(/de dépenses ce mois-ci, en partie estimées/)).parentElement).toHaveTextContent(/13\s600 FCFA/);
    expect(screen.getByText(/de bénéfice ce mois-ci/).closest("div")).toHaveTextContent(/46\s400 FCFA/);
    expect(screen.getByText(/1 facture de .* à saisir/)).toHaveAttribute("href", "#depenses");
    expect(screen.getByRole("listitem", { name: /novembre 2026 : revenus 0 FCFA, dépenses 5\s000 FCFA/ })).toBeInTheDocument();
  });

  it("dépenses : facture, tarif et mois précédent", async () => {
    location.hash = "#depenses";
    render(<Console domain="soonsign.com" />);
    expect(await screen.findByText("confirmés par une facture")).toBeInTheDocument();
    expect(row("Hetzner").getByText("Facture")).toBeInTheDocument();
    expect(row("Resend").getByText("Estimation")).toBeInTheDocument();
    expect(row("Resend").getByText(/2\s000 emails/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir Resend" }));
    const dlg = within(screen.getByRole("dialog"));
    await userEvent.type(dlg.getByLabelText("Montant payé"), "20");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer la facture" }));
    expect(api).toHaveBeenCalledWith("/api/console/expenses", { method: "POST", json: { service: "resend", month: finance.month, months: 1, amount: 20, currency: "USD", note: "" } });
    await userEvent.clear(dlg.getByLabelText("Montant fixe par mois"));
    await userEvent.type(dlg.getByLabelText("Montant fixe par mois"), "35");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer le tarif" }));
    const [, put] = api.mock.calls.find(([p]) => p === "/api/console/costs")!;
    expect(put.json.usd).toBe(600);
    expect(put.json.rates.resend).toEqual({ active: true, currency: "USD", fixed: 35, unit_price: 1, included: 1000 });
    expect(put.json.rates.hetzner.fixed).toBe(6000); // the others are sent back as they were
    await userEvent.click(screen.getByRole("button", { name: "Mois précédent" }));
    expect(api).toHaveBeenCalledWith(expect.stringMatching(/finance\?month=\d{4}-\d{2}-01$/));
  });

  it("rentabilité : par offre, par entreprise, avec le détail", async () => {
    location.hash = "#rentabilite";
    render(<Console domain="soonsign.com" />);
    await screen.findByRole("region", { name: "Par offre" });
    const client = within(screen.getByRole("region", { name: "Par entreprise" })).getAllByRole("row");
    expect(client[1]).toHaveTextContent(/Les Métis.*Plus que son offre.*Rentable/);
    expect(client[2]).toHaveTextContent(/Clinique Les Palmiers.*Sans revenu/);
    await userEvent.click(screen.getByRole("button", { name: "Les Métis" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(/612 documents sur 500.*Hetzner− 3\s000 FCFA/);
  });

  it("simulateur : frais fixes, quantités comprises et codes réservés à Business", () => {
    const zero = { clients: 0, documents: 0, gb: 0, price: 0 };
    const r = simulate(prices, { starter: { clients: 2, documents: 100, gb: 5, price: 10000 }, business: { clients: 1, documents: 200, gb: 0, price: 50000 }, enterprise: zero }, 5, 50);
    // 2 000 emails, 1 000 compris ; 100 SMS, tous pour Business
    expect(r).toMatchObject({ fixed: 12000, cost: 12000 + 600 + 1000, revenue: 70000, profit: 56400 });
    expect(r.lines[0]).toEqual({ plan: "starter", each: 300, gain: 9700, needed: 2 });
    expect(r.lines[1]).toMatchObject({ each: 1600, needed: 1 });
    expect(r.lines[2].needed).toBeNull();
  });

  it("tableau des entreprises, filtré par paiement", async () => {
    location.hash = "#entreprises";
    render(<Console domain="soonsign.com" />);
    await screen.findByText("Les Métis");
    expect(row("Les Métis").getByText("lesmetis.soonsign.com")).toBeInTheDocument();
    expect(row("Les Métis").getByText("En retard")).toBeInTheDocument();
    expect(row("Clinique Les Palmiers").getByText("Essai")).toBeInTheDocument();
    expect(row("Transit Bassam").getByText("Suspendu")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: /En retard 1/ }));
    expect(screen.queryByText("Transit Bassam")).toBeNull();
  });

  it("enregistrer un paiement : le montant suit la durée ; seul le dernier se supprime", async () => {
    render(<Console domain="soonsign.com" />);
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir Les Métis" }));
    const dlg = within(screen.getByRole("dialog"));
    expect(dlg.getByLabelText("Montant reçu (FCFA)")).toHaveValue(75000);
    await userEvent.selectOptions(dlg.getByLabelText("Durée payée"), "3");
    await userEvent.type(dlg.getByLabelText("Référence (facultatif)"), "OM-99");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer le paiement" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1/payments", { method: "POST", json: {
      amount: 225000, months: 3, method: "mobile_money", reference: "OM-99", paid_on: day(0) } });
    await userEvent.click(dlg.getByRole("button", { name: "Supprimer" })); // one only
    expect(api).not.toHaveBeenCalledWith("/api/console/payments/p2", expect.anything());
    await userEvent.click(dlg.getByRole("button", { name: "Confirmer" }));
    expect(api).toHaveBeenCalledWith("/api/console/payments/p2", { method: "DELETE" });
  });

  it("nouvelle entreprise : adresse déduite du nom, erreur puis succès", async () => {
    render(<Console domain="soonsign.com" />);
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

  it("gérer : suspendre, offre, prix, gratuit, conservation, invitation", async () => {
    location.hash = "#entreprises";
    render(<Console domain="soonsign.com" />);
    await screen.findByText("Les Métis");
    await userEvent.click(row("Les Métis").getByRole("button", { name: "Gérer Les Métis" }));
    let dlg = within(screen.getByRole("dialog"));
    await userEvent.selectOptions(dlg.getByLabelText("Offre"), "enterprise");
    await userEvent.click(dlg.getByRole("button", { name: "Changer d'offre" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { plan: "enterprise" } });
    await userEvent.type(dlg.getByLabelText("Prix convenu par mois (FCFA)"), "60000");
    await userEvent.click(dlg.getByRole("button", { name: "Enregistrer le prix" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { monthly_price: 60000 } });
    await userEvent.click(dlg.getByRole("switch", { name: /Client gratuit/ }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t1", { method: "PATCH", json: { free: true } });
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
    location.hash = "#entreprises";
    render(<Console domain="soonsign.com" />);
    await screen.findByText("Transit Bassam");
    await userEvent.click(row("Transit Bassam").getByRole("button", { name: "Gérer Transit Bassam" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Réactiver" }));
    expect(api).toHaveBeenCalledWith("/api/console/tenants/t3", { method: "PATCH", json: { status: "active" } });
  });
});
