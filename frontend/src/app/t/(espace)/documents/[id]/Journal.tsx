import { formatDateTime } from "@/lib/format";
import type { DocEvent, DocSigner } from "@/lib/types";

const PROOF: Record<string, string> = { email_code: "le code reçu par email", sms_code: "le code reçu par SMS",
  whatsapp_code: "le code reçu par WhatsApp", phone_match: "son numéro de téléphone" };
/** Where the codes went; `phone` is how events recorded the SMS before WhatsApp existed. */
const sentTo = (d: Record<string, unknown>) => [d.email, (d.sms ?? d.phone) && `SMS au ${d.sms ?? d.phone}`, d.whatsapp && `WhatsApp au ${d.whatsapp}`].filter(Boolean).join(" et ");

type Phrase = (who: string, data: Record<string, unknown>) => string;

const PHRASES: Record<string, Phrase> = {
  created: () => "Document créé",
  sent: (_, d) => (typeof d.signers === "number" ? `Envoyé à ${d.signers} ${d.signers > 1 ? "destinataires" : "destinataire"}` : "Envoyé pour signature"),
  opened: (w) => `${w} a ouvert le document`,
  page_viewed: (w, d) => `${w} a lu la page ${d.page}`,
  otp_sent: (w, d) => `Code envoyé à ${w}${sentTo(d) ? ` (${sentTo(d)})` : ""}`,
  otp_verified: (w) => `${w} a confirmé son code`,
  identity_verified: (w, d) => `${w} a prouvé son identité avec ${PROOF[String(d.method)] ?? PROOF.email_code}`,
  signed: (w) => `${w} a signé`,
  refused: (w, d) => `${w} a refusé de signer${d.reason ? ` : « ${d.reason} »` : ""}`,
  completed: () => "Toutes les signatures sont faites, document scellé",
  cancelled: () => "Envoi annulé",
  expired: () => "Date limite dépassée, document expiré",
  reminded: (w) => (w === "Le signataire" ? "Relance envoyée" : `Relance envoyée à ${w}`),
  trashed: () => "Mis à la corbeille",
  restored: () => "Restauré depuis la corbeille",
  moved: (_, d) => (d.folder ? `Classé dans le dossier « ${d.folder} »` : "Retiré de son dossier"),
  integrity_error: () => "Anomalie d'intégrité détectée",
};

/** One French sentence per audit event, with the signer's name and the IP when recorded. */
export function eventLabel(e: DocEvent, signers: DocSigner[]): string {
  const phrase = PHRASES[e.type];
  if (!phrase) return e.type;
  const who = signers.find((s) => s.id === e.signer_id)?.full_name ?? "Le signataire";
  return phrase(who, e.data ?? {}) + (e.ip ? ` — IP ${e.ip}` : "");
}

export function Journal({ events, signers }: { events: DocEvent[]; signers: DocSigner[] }) {
  return (
    <ol className="journal" aria-label="Journal">
      {events.map((e) => (
        <li key={e.id}>
          <time dateTime={e.created_at}>{formatDateTime(e.created_at)}</time>
          <span>{eventLabel(e, signers)}</span>
        </li>
      ))}
    </ol>
  );
}
