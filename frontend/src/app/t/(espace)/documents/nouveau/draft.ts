export type Field = { page: number; x: number; y: number; w: number; h: number };
export type Recipient = { key: string; full_name: string; email: string; phone: string; role: "signer" | "cc"; channel: "email" | "link" };
export type SignMode = "approval" | "read_required" | "receipt";

/** Everything the wizard collects before POST /send (field names follow the backend SendIn). */
export type Draft = {
  signers: Recipient[];
  sequential: boolean;
  signature_level: "simple" | "advanced";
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
export const blankRecipient = (): Recipient => ({ key: `r${++n}`, full_name: "", email: "", phone: "", role: "signer", channel: "email" });

export const emptyDraft = (): Draft => ({
  signers: [blankRecipient()], sequential: true, signature_level: "advanced", mode: "approval", watchers: [], placement: "auto", fields: {},
  initials_each_page: false, message: "", expires_at: "", folder_id: "",
});

/** Same rule as backend/app/services/verify.py::normalize_phone, for validation only. */
export function phoneDigits(raw: string): string {
  let d = raw.replace(/\D/g, "");
  if (d.startsWith("00")) d = d.slice(2);
  if (d.startsWith("225") && d.length > 10) d = d.slice(3);
  return d;
}

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const COLORS = ["#0E7490", "#C2410C", "#7C3AED", "#15803D", "#B91C1C", "#1D4ED8"];
