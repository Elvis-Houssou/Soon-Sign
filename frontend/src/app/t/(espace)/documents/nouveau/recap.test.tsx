import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { emptyDraft, type Draft } from "./draft";
import { StepRecap } from "./StepRecap";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const toast = vi.fn();
vi.mock("@/components/ui", async (orig) => ({ ...(await orig<typeof import("@/components/ui")>()), toast: (m: string) => toast(m) }));

const doc = { id: "d1", ref: "SS-1", title: "Bail", status: "draft", page_count: 2 };
const draft = (): Draft => ({
  ...emptyDraft(),
  signers: [
    { key: "a", full_name: "Awa", email: "a@x.ci", phone: "+225 07", role: "signer", channel: "email" },
    { key: "c", full_name: "Copie", email: "c@x.ci", phone: "", role: "cc", channel: "email" },
  ],
  placement: "manual",
  fields: { a: { page: 2, x: 0.1, y: 0.8, w: 0.3, h: 0.1 } },
});

beforeEach(() => {
  toast.mockReset();
  api.mockImplementation(async (path: string) => (path === "/api/folders" ? [{ id: "f1", name: "Contrats", parent_id: null }] : null));
});

describe("étape envoi", () => {
  it("envoie une seule fois et affiche les liens", async () => {
    let done!: (v: unknown) => void;
    api.mockImplementation((path: string) => (path === "/api/folders"
      ? Promise.resolve([{ id: "f1", name: "Contrats", parent_id: null }])
      : new Promise((r) => (done = r))));
    Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn().mockResolvedValue(undefined) }, configurable: true });
    render(<StepRecap doc={doc} initial={draft()} onBack={vi.fn()} />);
    expect(screen.getByText(/Awa/)).toBeInTheDocument();
    expect(screen.getByLabelText("À signer avant le")).toHaveAttribute("min");
    await userEvent.type(screen.getByLabelText("Message aux signataires"), "Bonjour");
    expect(screen.getByText("7 / 2000")).toBeInTheDocument();
    await userEvent.selectOptions(await screen.findByLabelText("Classer dans le coffre-fort"), "Contrats");
    await userEvent.dblClick(screen.getByRole("button", { name: "Envoyer" }));
    const sends = api.mock.calls.filter(([p]) => p === "/api/documents/d1/send");
    expect(sends).toHaveLength(1);
    expect(sends[0][1]).toEqual({ method: "POST", json: {
      signers: [
        { full_name: "Awa", email: "a@x.ci", phone: "+225 07", role: "signer", channel: "email", field: { page: 2, x: 0.1, y: 0.8, w: 0.3, h: 0.1 } },
        { full_name: "Copie", email: "c@x.ci", phone: null, role: "cc", channel: "email", field: null },
      ],
      signature_level: "advanced", phone_code: false, phone_via: null, mode: "approval", watchers: [], placement: "manual", sequential: true, initials_each_page: false,
      message: "Bonjour", expires_at: null, folder_id: "f1",
    } });
    done({ id: "d1", status: "sent", signers: [
      { id: "s1", full_name: "Awa", status: "notified", sign_url: "http://demo.localhost:3000/s/tok" },
      { id: "s2", full_name: "Copie", status: "notified", sign_url: null },
    ] });
    expect(await screen.findByText("Document envoyé")).toBeInTheDocument();
    expect(screen.getAllByLabelText(/Lien de signature/)).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Copier" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith("Lien copié"));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith("http://demo.localhost:3000/s/tok");
    const wa = screen.getByRole("link", { name: /WhatsApp/ });
    expect(wa.getAttribute("href")).toMatch(/^https:\/\/wa\.me\/\?text=/);
    expect(decodeURIComponent(wa.getAttribute("href")!.split("text=")[1])).toContain("http://demo.localhost:3000/s/tok");
  });

  it("erreur 422 affichée, on reste sur le récapitulatif", async () => {
    api.mockImplementation(async (path: string) => {
      if (path === "/api/folders") return [];
      throw new ApiError(422, "La date d'expiration doit être postérieure à aujourd'hui");
    });
    render(<StepRecap doc={doc} initial={draft()} onBack={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La date d'expiration doit être postérieure à aujourd'hui");
    expect(screen.getByRole("button", { name: "Envoyer" })).toBeEnabled();
  });
});
