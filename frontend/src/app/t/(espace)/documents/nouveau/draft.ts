import type { Me } from "@/lib/types";

export type Field = { page: number; x: number; y: number; w: number; h: number };
export type Recipient = { key: string; full_name: string; email: string; phone: string; role: "signer" | "cc"; channel: "email" | "link" | "both" };
export type SignMode = "approval" | "read_required" | "receipt";
export type Phones = Pick<Me, "sms" | "whatsapp">;

/** Everything the wizard collects before POST /send. */
export type Draft = {
  signers: Recipient[];
  sequential: boolean;
  /** What a signer proves before the document opens; a signer reached by email and by phone proves both. */
  verify: "none" | "email" | "sms" | "whatsapp";
  /** How codes reach the phones: worked out by phoneVia when the signers step ends. */
  phone_via: "sms" | "whatsapp" | null;
  mode: SignMode;
  watchers: string[];
  placement: "auto" | "manual";
  fields: Record<string, Field>;
  initials_each_page: boolean;
  message: string;
  expires_at: string;
  folder_id: string;
};

let n = 0;
export const blankRecipient = (role: Recipient["role"] = "signer"): Recipient => ({ key: `r${++n}`, full_name: "", email: "", phone: "", role, channel: "email" });

export const emptyDraft = (): Draft => ({
  signers: [blankRecipient()], sequential: true, verify: "email", phone_via: null, mode: "approval", watchers: [], placement: "auto", fields: {},
  initials_each_page: false, message: "", expires_at: "", folder_id: "",
});

export const isBoth = (s: Recipient) => s.role === "signer" && s.channel === "both";
export const byPhone = (s: Recipient) => s.role === "signer" && s.channel !== "email";

/** The way chosen; else, for signers reached both ways, the first one available (null: they type their number again). */
export function phoneVia(d: Pick<Draft, "signers" | "verify">, phones: Phones): Draft["phone_via"] {
  if (d.verify === "none") return null;
  if (d.verify !== "email") return d.verify;
  if (!d.signers.some(isBoth)) return null;
  return (["whatsapp", "sms"] as const).find((v) => phones[v] === "ready") ?? null;
}

/** This signer gets a code on the phone. */
export const needsMobile = (s: Recipient, d: Pick<Draft, "verify" | "phone_via">) =>
  s.role === "signer" && d.phone_via !== null && (d.verify !== "email" || s.channel === "both");

/** Same rule as backend/app/services/verify.py::normalize_phone, for validation only. */
export function phoneDigits(raw: string): string {
  let d = raw.replace(/\D/g, "");
  if (d.startsWith("00")) d = d.slice(2);
  if (d.startsWith("225") && d.length > 10) d = d.slice(3);
  return d;
}

/** Same rule as backend/app/sms.py::e164: an Ivorian mobile, or a foreign number with its country code. */
export function canText(raw: string): boolean {
  const t = raw.trim(), d = t.replace(/\D/g, "").replace(/^00/, "");
  return /^(225)?0[157]\d{8}$/.test(d) || (/^(\+|00)/.test(t) && !d.startsWith("225") && /^[1-9]\d{7,14}$/.test(d));
}

/** Same checks as the backend's _check_send, so most mistakes are caught before the request; `key` is the recipient to fix. */
export function check(d: Draft): { key?: string; text: string } | null {
  if (!d.signers.some((s) => s.role === "signer")) return { text: "Ajoutez au moins un signataire." };
  const seen = new Set<string>();
  for (const s of d.signers) {
    const name = s.full_name.trim(), email = s.email.trim(), phone = s.phone.trim(), bad = (text: string) => ({ key: s.key, text });
    const linkOnly = s.role === "signer" && s.channel === "link";
    if (!name) return bad("Le nom de chaque destinataire est obligatoire.");
    if (!(linkOnly && !email) && !EMAIL_RE.test(email)) return bad(email ? `Adresse email invalide : ${email}` : `Indiquez l'adresse email de ${name}.`);
    if (byPhone(s) && !phone) return bad(`Indiquez le numéro WhatsApp de ${name}.`);
    if (needsMobile(s, d) && !canText(phone))
      return bad(`Indiquez le numéro de mobile de ${name} pour lui envoyer le code. Exemple : 07 00 00 00 00, ou +33… pour l'étranger.`);
    if (byPhone(s) && !/^\d{8,15}$/.test(phoneDigits(phone))) return bad(`Numéro de téléphone invalide : ${phone}`);
    if (email && seen.has(email.toLowerCase())) return bad("Chaque destinataire doit avoir une adresse email différente.");
    seen.add(email.toLowerCase());
  }
  return null;
}

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const COLORS = ["#0E7490", "#C2410C", "#7C3AED", "#15803D", "#B91C1C", "#1D4ED8"];
