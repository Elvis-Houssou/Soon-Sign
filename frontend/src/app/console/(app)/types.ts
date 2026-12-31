import { formatDate } from "@/lib/format";
import type { PLANS } from "./TenantForm";

export type Billing = "trial" | "trial_over" | "paid" | "late" | "free" | "suspended";
export type Row = { id: string; slug: string; name: string; plan: keyof typeof PLANS; status: "trial" | "active" | "suspended";
  users: number; sent_this_month: number; trial_ends_at: string | null; created_at: string; retention_years: number;
  billing: Billing; paid_until: string | null; price: number | null; monthly_price: number | null; free: boolean;
  last_activity: string | null; never_activated: boolean; contact_email: string | null; contact_phone: string | null; from_site: boolean };
export type Payment = { id: string; tenant_id: string; tenant_name: string; amount: number; method: keyof typeof METHODS; reference: string;
  paid_on: string; months: number; covers_from: string; covers_until: string };

export const METHODS = { mobile_money: "Mobile money", card: "Carte bancaire", transfer: "Virement", cash: "Espèces", cheque: "Chèque" } as const;
export const BILLING: Record<Billing, { label: string; cls: string }> = {
  paid: { label: "À jour", cls: "b-termine" }, late: { label: "En retard", cls: "b-refuse" }, trial: { label: "Essai", cls: "b-envoye" },
  trial_over: { label: "Essai terminé", cls: "b-ouvert" }, free: { label: "Gratuit", cls: "b-partiel" }, suspended: { label: "Suspendu", cls: "b-brouillon" },
};

const number = new Intl.NumberFormat("fr-FR");
export const fcfa = (n: number) => `${number.format(n)} FCFA`;

// Abidjan is UTC+0 all year: the UTC date is the local date.
export const today = () => new Date().toISOString().slice(0, 10);
export const daysTo = (iso: string, from = today()) => Math.round((Date.parse(iso.slice(0, 10)) - Date.parse(from)) / 864e5);

/** "aujourd'hui", "il y a 3 jours", then the date. */
export function ago(iso: string | null): string {
  if (!iso) return "Jamais utilisé";
  const n = -daysTo(iso);
  return n <= 0 ? "Aujourd'hui" : n === 1 ? "Hier" : n < 30 ? `Il y a ${n} jours` : `Le ${formatDate(iso)}`;
}

/** What the state means for this client, in a few words. */
export function billingNote(r: Row): string {
  if (r.billing === "paid") return `Payé jusqu'au ${formatDate(r.paid_until!)}`;
  if (r.billing === "late") return r.paid_until ? `Depuis le ${formatDate(r.paid_until)}` : "Aucun paiement enregistré";
  if (r.billing === "trial" || r.billing === "trial_over") return r.trial_ends_at ? `${r.billing === "trial" ? "Jusqu'au" : "Depuis le"} ${formatDate(r.trial_ends_at)}` : "";
  return r.billing === "free" ? "Offert par Soon" : "Accès coupé";
}

export type Todo = { row: Row; what: string; urgent: boolean };
/** Clients to call: late first, then trials to convert, clients past their plan, and those who never came in. */
export function todos(rows: Row[], over: string[] = []): Todo[] {
  const late = rows.filter((r) => r.billing === "late").map((row) => ({ row, urgent: true, what: row.paid_until
    ? `Paiement en retard de ${Math.max(1, -daysTo(row.paid_until))} jour${-daysTo(row.paid_until) > 1 ? "s" : ""}` : "Client actif, aucun paiement enregistré" }));
  const ended = rows.filter((r) => r.billing === "trial_over").map((row) => ({ row, urgent: true, what: "Essai terminé : à convertir ou à suspendre" }));
  const soon = rows.filter((r) => r.billing === "trial" && r.trial_ends_at && daysTo(r.trial_ends_at) <= 7).map((row) => ({ row, urgent: false,
    what: `Essai terminé ${daysTo(row.trial_ends_at!) === 0 ? "ce soir" : daysTo(row.trial_ends_at!) === 1 ? "demain" : `dans ${daysTo(row.trial_ends_at!)} jours`}` }));
  const known = new Set([...late, ...ended, ...soon].map((t) => t.row.id)); // one line per client, the most pressing
  const big = rows.filter((r) => over.includes(r.id) && !known.has(r.id)).map((row) => ({ row, urgent: false, what: "Utilise plus que son offre : proposez l'offre au-dessus" }));
  const idle = rows.filter((r) => r.never_activated && r.status !== "suspended" && !known.has(r.id) && !over.includes(r.id)).map((row) => ({ row, urgent: false, what: "N'a pas encore ouvert son espace" }));
  return [...late, ...ended, ...soon, ...big, ...idle];
}

export type Currency = "XOF" | "EUR" | "USD";
export type Drive = "storage" | "email" | "sms" | "whatsapp";
export type Used = Record<Drive | "document", number>; // storage in GB
export type Price = { id: string; name: string; group: string; role: string; source: string; checked: boolean; drives: Drive | null; unit: string;
  active: boolean; currency: Currency; fixed: number; unit_price: number; included: number; fixed_xof: number; unit_xof: number };
export type ServiceMonth = { id: string; used: number | null; estimate: number; invoiced: number | null; cost: number; missing: boolean };
export type TenantMonth = Used & { id: string; name: string; plan: keyof typeof PLANS; free: boolean; open: boolean; over: boolean;
  quota: [documents: number, gb: number] | null; revenue: number; cost: number; margin: number; by_service: Record<string, number> };
export type Total = { revenue: number; cost: number; received: number; margin: number; estimated: boolean };
export type Expense = { id: string; service: string; month: string; months: number; amount: number; currency: Currency; amount_xof: number; note: string };
export type Finance = { month: string; first_month: string; missing: string[]; services: ServiceMonth[]; tenants: TenantMonth[]; total: Total;
  history: (Total & { month: string })[]; usd: number; prices: Price[]; expenses: Expense[] };

export const CURRENCIES: Record<Currency, string> = { XOF: "FCFA", EUR: "Euro", USD: "Dollar" };
export const money = (n: number, c: Currency) => c === "XOF" ? fcfa(n) : `${n.toLocaleString("fr-FR", { maximumFractionDigits: 4 })} ${c === "EUR" ? "€" : "$"}`;
export const plural = (n: number, one: string, many = `${one}s`) => `${number.format(n)} ${n > 1 ? many : one}`;
export const gigas = (gb: number) => gb >= 1 ? `${gb.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} Go` : gb > 0 && gb < 0.001 ? "moins de 1 Mo" : `${number.format(Math.round(gb * 1000))} Mo`;
export const percent = (part: number, whole: number) => whole ? `${number.format(Math.round((part / whole) * 100))} %` : "—";

const long = new Intl.DateTimeFormat("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" });
export const monthName = (iso: string) => long.format(new Date(`${iso.slice(0, 7)}-01T00:00:00Z`));
export function addMonth(iso: string, n: number): string {
  const [y, m] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1 + n, 1)).toISOString().slice(0, 10);
}

export function consumption(drives: Drive | null, n: number | null): string {
  if (!drives || n === null) return "Montant fixe";
  if (drives === "storage") return `${gigas(n)} gardés`;
  return drives === "email" ? plural(n, "email") : drives === "sms" ? `${number.format(n)} SMS` : plural(n, "message");
}

export type Mix = { clients: number; documents: number; gb: number; price: number };
/** What a month would give: `mix` is one line per plan; codes go to phones only from Business up, as in the app. */
export function simulate(prices: Price[], mix: Record<keyof typeof PLANS, Mix>, emailsPerDoc: number, codesPer100: number) {
  const sms = prices.some((p) => p.drives === "sms" && p.active);
  const needs = (plan: keyof typeof PLANS): Record<Drive, number> => {
    const codes = plan === "starter" ? 0 : (mix[plan].documents * codesPer100) / 100;
    return { storage: mix[plan].gb, email: mix[plan].documents * emailsPerDoc, sms: sms ? codes : 0, whatsapp: sms ? 0 : codes };
  };
  const plans = Object.keys(mix) as (keyof typeof PLANS)[];
  const fixed = prices.reduce((s, p) => s + p.fixed_xof, 0);
  let cost = fixed;
  for (const p of prices) if (p.drives) {
    const total = plans.reduce((s, plan) => s + needs(plan)[p.drives!] * mix[plan].clients, 0);
    cost += Math.max(0, total - p.included) * p.unit_xof;
  }
  const revenue = plans.reduce((s, plan) => s + mix[plan].price * mix[plan].clients, 0);
  // per client, free allowances left out: the real cost is never above
  const lines = plans.map((plan) => {
    const each = prices.reduce((s, p) => s + (p.drives ? needs(plan)[p.drives] * p.unit_xof : 0), 0), gain = mix[plan].price - each;
    return { plan, each: Math.round(each), gain: Math.round(gain), needed: gain > 0 ? Math.ceil(fixed / gain) : null };
  });
  return { fixed: Math.round(fixed), cost: Math.round(cost), revenue, profit: Math.round(revenue - cost), lines };
}
