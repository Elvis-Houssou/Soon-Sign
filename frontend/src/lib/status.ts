const DOC: Record<string, { label: string; cls: string }> = {
  draft: { label: "Brouillon", cls: "b-brouillon" },
  sent: { label: "Envoyé", cls: "b-envoye" },
  completed: { label: "Terminé", cls: "b-termine" },
  refused: { label: "Refusé", cls: "b-refuse" },
  expired: { label: "Expiré", cls: "b-expire" },
  cancelled: { label: "Annulé", cls: "b-expire" },
};

export function docStatus(status: string, signersDone: number): { label: string; cls: string } {
  if (status === "sent" && signersDone > 0) return { label: "Signé partiellement", cls: "b-partiel" };
  return DOC[status] ?? { label: status, cls: "b-brouillon" };
}

const SIGNER: Record<string, string> = { pending: "En attente", notified: "Envoyé", opened: "Ouvert", signed: "Signé", refused: "Refusé" };
export const signerStatusLabel = (s: string) => SIGNER[s] ?? s;
