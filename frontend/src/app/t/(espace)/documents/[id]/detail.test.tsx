import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import type { DocDetail } from "@/lib/types";
import { Detail } from "./Detail";
import { eventLabel } from "./Journal";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));

const awa = { id: "s1", position: 1, full_name: "Awa Koné", email: "awa@x.ci", phone: null, role: "signer", status: "signed",
  signed_at: "2026-12-08T10:15:00Z", refuse_reason: null, pages_viewed: [1, 2], channel: "email" as const,
  opened_at: "2026-12-08T10:00:00Z", sign_url: null, verify_blocked: false };
const base = (over: Partial<DocDetail> = {}): DocDetail => ({
  id: "d1", ref: "SS-2026-00001", title: "Contrat 2027", status: "completed", folder_id: null, signature_level: "advanced",
  mode: "approval", watchers: [], can_edit: true,
  placement: "auto", sequential: true, initials_each_page: false, message: "", expires_at: null, created_by: "u1",
  created_at: "2026-12-08T09:00:00Z", sent_at: "2026-12-08T09:05:00Z", completed_at: "2026-12-08T10:15:00Z", deleted_at: null,
  retention_until: "2036-12-08",
  signers: [awa],
  versions: [
    { id: "v1", seq: 1, kind: "original", label: "Fichier importé", sha256: "abcdef0123456789ffff", created_at: "2026-12-08T09:00:00Z" },
    { id: "v2", seq: 2, kind: "final", label: "Document signé", sha256: "1234", created_at: "2026-12-08T10:15:00Z" },
    { id: "v3", seq: 3, kind: "certificate", label: "Certificat de preuve", sha256: "5678", created_at: "2026-12-08T10:15:00Z" },
  ],
  events: [
    { id: "e1", type: "created", signer_id: null, ip: "10.0.0.1", user_agent: null, data: {}, created_at: "2026-12-08T09:00:00Z" },
    { id: "e2", type: "signed", signer_id: "s1", ip: "41.202.1.1", user_agent: null, data: {}, created_at: "2026-12-08T10:15:00Z" },
  ],
  ...over,
});

function serve(...docs: DocDetail[]) {
  let i = 0;
  api.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (!init?.method) return docs[Math.min(i++, docs.length - 1)];
    return null;
  });
}

beforeEach(() => { api.mockReset(); toast.mockReset(); push.mockReset(); });

describe("eventLabel", () => {
  const s = [{ ...awa }];
  const e = (type: string, extra: object = {}) => ({ id: "x", type, signer_id: "s1", ip: null, user_agent: null, data: {}, created_at: "", ...extra });
  it("phrases en français, nom et IP", () => {
    expect(eventLabel(e("signed", { ip: "41.202.1.1" }), s)).toBe("Awa Koné a signé — IP 41.202.1.1");
    expect(eventLabel(e("page_viewed", { data: { page: 3 } }), s)).toBe("Awa Koné a lu la page 3");
    expect(eventLabel(e("refused", { data: { reason: "Montant erroné" } }), s)).toBe("Awa Koné a refusé de signer : « Montant erroné »");
    for (const t of ["created", "sent", "opened", "otp_sent", "otp_verified", "completed", "cancelled", "expired", "reminded", "trashed", "restored"])
      expect(eventLabel(e(t), s)).not.toBe(t);
    expect(eventLabel(e("autre_chose"), s)).toBe("autre_chose");
  });
});

describe("détail du document", () => {
  it("document terminé : en-tête, signataires, versions, téléchargements, journal", async () => {
    serve(base());
    render(<Detail id="d1" isAdmin={false} />);
    expect(await screen.findByRole("heading", { name: "Contrat 2027" })).toBeInTheDocument();
    expect(screen.getByText("SS-2026-00001")).toBeInTheDocument();
    expect(screen.getByText("Terminé")).toBeInTheDocument();
    expect(screen.getByText(/Envoyé le/)).toBeInTheDocument();
    expect(screen.getByText(/Conservé jusqu'au 8 déc.? 2036/)).toBeInTheDocument();
    const signers = within(screen.getByRole("list", { name: "Signataires" }));
    expect(signers.getByText("Awa Koné")).toBeInTheDocument();
    expect(signers.getByText(/Signé le/)).toBeInTheDocument();
    expect(signers.getByText("2 pages lues")).toBeInTheDocument();
    const versions = within(screen.getByRole("list", { name: "Versions" }));
    expect(versions.getAllByRole("link", { name: /Télécharger/ })[0]).toHaveAttribute("href", "/api/versions/v1/download");
    expect(versions.getByText("Fichier importé").closest("li")).toHaveAttribute("title", expect.stringContaining("abcdef012345"));
    expect(screen.getByRole("link", { name: "Télécharger le document signé" })).toHaveAttribute("href", "/api/versions/v2/download");
    expect(screen.getByRole("link", { name: "Certificat de preuve" })).toHaveAttribute("href", "/api/versions/v3/download");
    expect(screen.getByText("Awa Koné a signé — IP 41.202.1.1")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Relancer" })).toBeNull();
    expect(screen.getByRole("button", { name: "Mettre à la corbeille" })).toBeInTheDocument();
  });

  it("envoyé : relancer et annuler l'envoi", async () => {
    const sent = base({ status: "sent", completed_at: null, signers: [{ ...awa, status: "notified", signed_at: null, pages_viewed: [] }] });
    serve(sent, sent, { ...sent, status: "cancelled" });
    render(<Detail id="d1" isAdmin={false} />);
    expect(screen.queryByRole("link", { name: "Télécharger le document signé" })).toBeNull();
    await userEvent.click(await screen.findByRole("button", { name: "Relancer" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/remind", { method: "POST" });
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Relance envoyée"));
    await userEvent.click(screen.getByRole("button", { name: "Annuler l'envoi" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Annuler l'envoi" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/cancel", { method: "POST" });
    expect(await screen.findByText("Annulé")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mettre à la corbeille" })).toBeInTheDocument();
  });

  it("refus du backend affiché", async () => {
    serve(base({ status: "draft" }));
    api.mockImplementation(async (_p: string, init?: { method?: string }) => {
      if (init?.method === "DELETE") throw new ApiError(409, "Annulez d'abord l'envoi du document.");
      return base({ status: "draft" });
    });
    render(<Detail id="d1" isAdmin={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "Mettre à la corbeille" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Annulez d'abord l'envoi du document."));
  });

  it("corbeille : restaurer ; suppression définitive pour les administrateurs", async () => {
    const trashed = base({ deleted_at: "2026-12-09T08:00:00Z" });
    serve(trashed, base());
    const { unmount } = render(<Detail id="d1" isAdmin={false} />);
    expect(await screen.findByRole("button", { name: "Restaurer" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Supprimer définitivement" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Mettre à la corbeille" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Restaurer" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/restore", { method: "POST" });
    expect(await screen.findByRole("button", { name: "Mettre à la corbeille" })).toBeInTheDocument();
    unmount();

    serve(trashed);
    render(<Detail id="d1" isAdmin />);
    await userEvent.click(await screen.findByRole("button", { name: "Supprimer définitivement" }));
    const dlg = within(screen.getByRole("dialog"));
    expect(dlg.getByText(/Cette action est définitive\./)).toBeInTheDocument();
    await userEvent.click(dlg.getByRole("button", { name: "Supprimer définitivement" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1?permanent=true", { method: "DELETE" });
    await waitFor(() => expect(push).toHaveBeenCalledWith("/coffre-fort?vue=corbeille"));
  });

  it("collègue en suivi : lecture seule ; lien WhatsApp du destinataire pour l'expéditeur", async () => {
    const link = { ...awa, id: "s2", full_name: "Awa Traoré", email: null, phone: "0701020304", channel: "link" as const,
      status: "opened", signed_at: null, sign_url: "https://x/s/tok" };
    serve(base({ status: "sent", mode: "receipt", signers: [link], watchers: [{ id: "u2", full_name: "Marie Konan" }], can_edit: false }));
    render(<Detail id="d1" isAdmin={false} />);
    expect(await screen.findByText("Marie Konan")).toBeInTheDocument();
    expect(screen.getByText(/Seul son expéditeur peut le relancer/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Relancer" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Retirer Marie/ })).toBeNull();
    expect(screen.getByText("Accusé de réception")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "WhatsApp" })).toHaveAttribute("href", expect.stringContaining(encodeURIComponent("https://x/s/tok")));
  });

  it("lien bloqué après 5 numéros faux : l'expéditeur le débloque", async () => {
    serve(base({ status: "sent", signers: [{ ...awa, status: "notified", signed_at: null, channel: "link", verify_blocked: true }] }));
    render(<Detail id="d1" isAdmin={false} />);
    expect(await screen.findByText(/Lien bloqué : 5 numéros incorrects/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Débloquer" }));
    expect(api).toHaveBeenCalledWith("/api/documents/d1/signers/s1/unblock", { method: "POST" });
  });
});
