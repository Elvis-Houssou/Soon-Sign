import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { SignFlow } from "./SignFlow";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const loadPdf = vi.hoisted(() => vi.fn());
vi.mock("@/lib/pdf", () => ({ loadPdf: (...a: unknown[]) => loadPdf(...a) }));
vi.mock("@/components/PdfPage", () => ({ PdfPage: ({ page }: { page: number }) => <div data-testid="pdfpage">{page}</div> }));
vi.mock("./SignaturePad", () => ({
  SignaturePad: ({ onChange }: { onChange: (v: string | null) => void }) => <button type="button" onClick={() => onChange("UE5H")}>Tracer</button>,
}));

const observed: { el: Element; cb: IntersectionObserverCallback }[] = [];
class IO {
  constructor(private cb: IntersectionObserverCallback) {}
  observe(el: Element) { observed.push({ el, cb: this.cb }); }
  unobserve() {}
  disconnect() {}
}
const show = (page: number) => {
  const o = observed.find((x) => x.el.getAttribute("data-page") === String(page))!;
  o.cb([{ isIntersecting: true, intersectionRatio: 0.8, target: o.el } as unknown as IntersectionObserverEntry], {} as IntersectionObserver);
};

const details = (level = "advanced", over: { mode?: string; status?: string; locked?: string } = {}) => ({
  document: { title: "Contrat 2027", ref: "SS-1", page_count: over.locked ? null : 3, expires_at: null, signature_level: level,
    mode: over.mode ?? "approval", status: "sent" },
  signer: { full_name: "Koffi Yao", email_masked: "k••••@gmail.com", status: over.status ?? "opened", channel: "email" },
  verification: { required: !!over.locked, checks: (over.locked ?? "email_code").split("+").map((method) => ({ method, target: method === "email_code" ? "k***@gmail.com" : "•• •• •• 04" })) },
  sender: { full_name: "Aïcha Kouassi" },
  tenant: { app_name: "Les Métis", color: "#0F5C4A", mono: "LM", logo_url: null },
});

function serve(level = "advanced", over: Record<string, (body?: unknown) => unknown> = {}, opts: Parameters<typeof details>[1] = {}) {
  api.mockImplementation(async (path: string, init?: { method?: string; json?: unknown }) => {
    const route = path.replace("/api/sign/tok", "") || "/";
    if (over[route]) return over[route](init?.json);
    if (route === "/") return details(level, opts);
    if (route === "/sign") return { status: "signed", document_status: "completed" };
    if (route === "/refuse") return { status: "refused", document_status: "refused" };
    return null;
  });
}

beforeEach(() => {
  api.mockReset();
  loadPdf.mockReset().mockResolvedValue({ numPages: 3 });
  observed.length = 0;
  vi.stubGlobal("IntersectionObserver", IO);
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
});

const signCalls = () => api.mock.calls.filter(([p]) => p === "/api/sign/tok/sign");

describe("page du signataire", () => {
  it("lien mort : message du backend, pas de lecteur", async () => {
    api.mockRejectedValue(new ApiError(410, "Ce document a été annulé par l'expéditeur"));
    render(<SignFlow token="tok" />);
    expect(await screen.findByRole("heading", { name: "Ce lien n'est plus valide" })).toBeInTheDocument();
    expect(screen.getByText("Ce document a été annulé par l'expéditeur")).toBeInTheDocument();
    expect(screen.queryByTestId("pdfpage")).toBeNull();
  });

  it("PDF impossible à charger : message et Réessayer, puis écran de fin si le lien est mort", async () => {
    serve("simple");
    loadPdf.mockRejectedValueOnce(new Error("network"));
    render(<SignFlow token="tok" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Le document n'a pas pu être chargé.");
    api.mockRejectedValue(new ApiError(410, "Ce document a été annulé par l'expéditeur"));
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByRole("heading", { name: "Ce lien n'est plus valide" })).toBeInTheDocument();
  });

  it("PDF : Réessayer recharge le document", async () => {
    serve("simple");
    loadPdf.mockRejectedValueOnce(new Error("network"));
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Réessayer" }));
    await waitFor(() => expect(loadPdf).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull());
  });

  it("pas encore son tour : le message seul", async () => {
    api.mockRejectedValue(new ApiError(409, "Ce n'est pas encore votre tour de signer. Vous recevrez un email."));
    render(<SignFlow token="tok" />);
    expect(await screen.findByRole("heading", { name: "Ce n'est pas encore votre tour de signer. Vous recevrez un email." })).toBeInTheDocument();
  });

  it("lecture : en-tête, compteur, page lue après 1 s, une seule fois", async () => {
    serve();
    render(<SignFlow token="tok" />);
    expect(await screen.findByText("Aïcha Kouassi vous invite à signer « Contrat 2027 »")).toBeInTheDocument();
    expect(screen.getByText("Les Métis")).toBeInTheDocument();
    expect(await screen.findAllByTestId("pdfpage")).toHaveLength(3);
    expect(screen.getByText("Page 1 sur 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Agrandir" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Réduire" })).toBeInTheDocument();
    act(() => show(2));
    expect(screen.getByText("Page 2 sur 3")).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 1100));
    act(() => show(2));
    await new Promise((r) => setTimeout(r, 1100));
    const viewed = api.mock.calls.filter(([p]) => p === "/api/sign/tok/viewed");
    expect(viewed).toEqual([["/api/sign/tok/viewed", { method: "POST", json: { page: 2 } }]]);
    await userEvent.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled();
  });

  it("signature : une seule requête, écran final avec téléchargement", async () => {
    let done!: (v: unknown) => void;
    serve("advanced", { "/sign": () => new Promise((r) => (done = r)) });
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Passer et signer" }));
    const sheet = within(screen.getByRole("dialog"));
    expect(sheet.getByLabelText("Nom complet")).toHaveValue("Koffi Yao");
    await userEvent.click(sheet.getByRole("button", { name: "Signer le document" }));
    expect(sheet.getByRole("alert")).toHaveTextContent("Cochez « Lu et approuvé »");
    await userEvent.click(sheet.getByLabelText(/Lu et approuvé/));
    await userEvent.click(sheet.getByRole("tab", { name: "Écrire" }));
    expect(sheet.getByTestId("typed")).toHaveTextContent("Koffi Yao");
    await userEvent.click(sheet.getByRole("tab", { name: "Dessiner" }));
    await userEvent.click(sheet.getByRole("button", { name: "Tracer" }));
    await userEvent.click(sheet.getByRole("button", { name: "Signer le document" }));
    expect(sheet.getByRole("alert")).toHaveTextContent("Indiquez où vous signez");
    await userEvent.type(sheet.getByLabelText("Fait à"), "Abidjan");
    await userEvent.dblClick(sheet.getByRole("button", { name: "Signer le document" }));
    expect(signCalls()).toHaveLength(1);
    expect(signCalls()[0][1]).toEqual({ method: "POST", json: {
      approved: true, full_name: "Koffi Yao", place: "Abidjan", signature_png_b64: "UE5H" } });
    done({ status: "signed", document_status: "sent" });
    expect(await screen.findByRole("heading", { name: "Document signé" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Télécharger mon exemplaire" })).toHaveAttribute("href", "/api/sign/tok/pdf");
  });

  it("vérification par code avant d'ouvrir : rien du document avant", async () => {
    let verified = false;
    serve("advanced", { "/": () => details("advanced", verified ? {} : { locked: "email_code" }),
      "/verify": (b) => { if ((b as { code: string }).code !== "123456") throw new ApiError(400, "Code incorrect"); verified = true; return null; } });
    render(<SignFlow token="tok" />);
    expect(await screen.findByRole("heading", { name: "Confirmez que vous êtes Koffi Yao" })).toBeInTheDocument();
    expect(screen.queryByTestId("pdfpage")).toBeNull();
    expect(loadPdf).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Recevoir le code" }));
    expect(api).toHaveBeenCalledWith("/api/sign/tok/otp", { method: "POST" });
    const code = await screen.findByLabelText("Code à 6 chiffres");
    expect(code).toHaveAttribute("autocomplete", "one-time-code");
    expect(screen.getByRole("button", { name: /Renvoyer le code/ })).toBeDisabled();
    await userEvent.type(code, "000000");
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir le document" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Code incorrect");
    await userEvent.clear(code);
    await userEvent.type(code, "123456");
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir le document" }));
    expect(await screen.findAllByTestId("pdfpage")).toHaveLength(3);
  });

  it("lien WhatsApp : le destinataire retape son numéro", async () => {
    let verified = false;
    serve("advanced", { "/": () => details("advanced", verified ? {} : { locked: "phone_match" }),
      "/verify": () => { verified = true; return null; } });
    render(<SignFlow token="tok" />);
    await userEvent.type(await screen.findByLabelText("Votre numéro de téléphone"), "07 01 02 03 04");
    expect(screen.getByText(/il se termine par 04/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir le document" }));
    expect(api).toHaveBeenCalledWith("/api/sign/tok/verify", { method: "POST", json: { phone: "07 01 02 03 04" } });
    expect(api).not.toHaveBeenCalledWith("/api/sign/tok/otp", expect.anything());
    expect(await screen.findAllByTestId("pdfpage")).toHaveLength(3);
  });

  it("email et WhatsApp : deux codes, tapés sur le même écran", async () => {
    let verified = false;
    serve("advanced", { "/": () => details("advanced", verified ? {} : { locked: "email_code+whatsapp_code" }),
      "/verify": () => { verified = true; return null; } });
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Recevoir les codes" }));
    await userEvent.type(await screen.findByLabelText("Code reçu par email"), "123456");
    expect(screen.getByRole("button", { name: "Ouvrir le document" })).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Code reçu par WhatsApp"), "654321");
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir le document" }));
    expect(api).toHaveBeenCalledWith("/api/sign/tok/verify", { method: "POST", json: { code: "123456654321" } });
    expect(await screen.findAllByTestId("pdfpage")).toHaveLength(3);
  });

  it("email et téléphone sans code : le code reçu et le numéro", async () => {
    serve("advanced", { "/": () => details("advanced", { locked: "email_code+phone_match" }) });
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Recevoir le code" }));
    await userEvent.type(await screen.findByLabelText("Code à 6 chiffres"), "123456");
    await userEvent.type(screen.getByLabelText("Votre numéro de téléphone"), "0701020304");
    await userEvent.click(screen.getByRole("button", { name: "Ouvrir le document" }));
    expect(api).toHaveBeenCalledWith("/api/sign/tok/verify", { method: "POST", json: { code: "123456", phone: "0701020304" } });
  });

  it("accusé de réception : pas de refus, signer puis lire et télécharger", async () => {
    serve("simple", {}, { mode: "receipt" });
    render(<SignFlow token="tok" />);
    expect(await screen.findByText("Aïcha Kouassi vous a envoyé « Contrat 2027 »")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Refuser" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Accuser réception" }));
    const sheet = within(screen.getByRole("dialog"));
    await userEvent.click(sheet.getByRole("button", { name: "Accuser réception" }));
    expect(sheet.getByRole("alert")).toHaveTextContent("Cochez « J'ai bien reçu ce document »");
    await userEvent.click(sheet.getByLabelText(/J'ai bien reçu ce document/));
    await userEvent.click(sheet.getByRole("tab", { name: "Écrire" }));
    await userEvent.type(sheet.getByLabelText("Fait à"), "Abidjan");
    await userEvent.click(sheet.getByRole("button", { name: "Accuser réception" }));
    expect(await screen.findByText(/Réception confirmée/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Télécharger mon exemplaire" })).toBeInTheDocument();
    expect(screen.getAllByTestId("pdfpage")).toHaveLength(3);
    expect(screen.queryByRole("button", { name: "Accuser réception" })).toBeNull();
  });

  it("lecture obligatoire : pas de raccourci, Signer bloqué tant que tout n'est pas lu", async () => {
    serve("simple", {}, { mode: "read_required" });
    render(<SignFlow token="tok" />);
    await screen.findAllByTestId("pdfpage");
    await waitFor(() => expect(observed).not.toHaveLength(0)); // the pages are watched just after they appear
    expect(screen.queryByRole("button", { name: "Passer et signer" })).toBeNull();
    act(() => show(3));
    expect(screen.getByRole("button", { name: "Signer" })).toBeDisabled();
    expect(screen.getByText("Lisez toutes les pages pour pouvoir signer (0 sur 3).")).toBeInTheDocument();
    for (const p of [1, 2, 3]) act(() => show(p));
    await new Promise((r) => setTimeout(r, 1100));
    act(() => show(3));
    expect(screen.getByRole("button", { name: "Signer" })).toBeEnabled();
  });

  it("déjà signé, revenu sur le lien : lecture et téléchargement seulement", async () => {
    serve("simple", {}, { status: "signed" });
    render(<SignFlow token="tok" />);
    expect(await screen.findByText("Vous avez signé ce document.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Refuser" })).toBeNull();
    expect(screen.getByRole("link", { name: "Télécharger mon exemplaire" })).toBeInTheDocument();
  });

  it("signature simple : pas de code", async () => {
    serve("simple");
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Passer et signer" }));
    const sheet = within(screen.getByRole("dialog"));
    await userEvent.click(sheet.getByLabelText(/Lu et approuvé/));
    await userEvent.click(sheet.getByRole("button", { name: "Tracer" }));
    await userEvent.type(sheet.getByLabelText("Fait à"), "Abidjan");
    await userEvent.click(sheet.getByRole("button", { name: "Signer le document" }));
    await waitFor(() => expect(signCalls()).toHaveLength(1));
    expect(api).not.toHaveBeenCalledWith("/api/sign/tok/otp", expect.anything());
    expect(screen.queryByText(/Confirmez que vous êtes/)).toBeNull();
    expect(signCalls()[0][1].json).not.toHaveProperty("otp");
  });

  it("refuser avec un motif", async () => {
    serve();
    render(<SignFlow token="tok" />);
    await userEvent.click(await screen.findByRole("button", { name: "Refuser" }));
    const dlg = within(screen.getByRole("dialog"));
    await userEvent.click(dlg.getByRole("button", { name: "Envoyer le refus" }));
    expect(api).not.toHaveBeenCalledWith("/api/sign/tok/refuse", expect.anything());
    await userEvent.type(dlg.getByLabelText("Motif du refus"), "Montant erroné");
    await userEvent.click(dlg.getByRole("button", { name: "Envoyer le refus" }));
    expect(api).toHaveBeenCalledWith("/api/sign/tok/refuse", { method: "POST", json: { reason: "Montant erroné" } });
    expect(await screen.findByText("Vous avez refusé de signer ce document.")).toBeInTheDocument();
  });
});
