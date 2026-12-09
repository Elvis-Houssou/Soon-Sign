import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, safeNext } from "./api";

const reply = (status: number, body?: unknown) =>
  vi.fn().mockResolvedValue(new Response(body === undefined ? null : JSON.stringify(body), { status }));

let assign: ReturnType<typeof vi.fn>;
beforeEach(() => {
  assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, pathname: "/coffre-fort", search: "?dossier=1", assign });
});
afterEach(() => vi.unstubAllGlobals());

describe("api", () => {
  it("rend le detail du backend", async () => {
    vi.stubGlobal("fetch", reply(409, { detail: "Annulez d'abord l'envoi du document." }));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 409, message: "Annulez d'abord l'envoi du document." });
  });
  it("rend le premier message d'une 422 de validation", async () => {
    vi.stubGlobal("fetch", reply(422, { detail: [{ msg: "field required" }] }));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 422, message: "field required" });
  });
  it("message générique sans detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>", { status: 500 })));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 500, message: "Une erreur est survenue." });
  });
  it("erreur sans JSON : message selon le statut", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>413</html>", { status: 413 })));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 413, message: "Fichier trop volumineux. Réduisez le nombre de pages ou la taille du fichier." });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>", { status: 502 })));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 502, message: "Connexion impossible. Vérifiez votre réseau et réessayez." });
  });
  it("réseau coupé", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed")));
    await expect(api("/api/x")).rejects.toMatchObject({ status: 0, message: "Connexion impossible. Vérifiez votre réseau et réessayez." });
  });
  it("401 renvoie vers la connexion en gardant la page", async () => {
    vi.stubGlobal("fetch", reply(401, { detail: "Session expirée, veuillez vous reconnecter" }));
    await expect(api("/api/documents", { method: "POST" })).rejects.toMatchObject({ status: 401 });
    expect(assign).toHaveBeenCalledWith("/connexion?suite=%2Fcoffre-fort%3Fdossier%3D1");
  });
  it("401 sur /api/auth/* ne redirige pas", async () => {
    vi.stubGlobal("fetch", reply(401, { detail: "Email ou mot de passe incorrect" }));
    await expect(api("/api/auth/login", { method: "POST" })).rejects.toMatchObject({ status: 401, message: "Email ou mot de passe incorrect" });
    expect(assign).not.toHaveBeenCalled();
  });
  it("204 → undefined ; json → corps JSON", async () => {
    const f = reply(204);
    vi.stubGlobal("fetch", f);
    await expect(api("/api/x", { method: "POST", json: { a: 1 } })).resolves.toBeUndefined();
    const [, init] = f.mock.calls[0];
    expect(init.body).toBe('{"a":1}');
    expect(new Headers(init.headers).get("content-type")).toBe("application/json");
    expect(init.credentials).toBe("same-origin");
  });
  it("200 → JSON", async () => {
    vi.stubGlobal("fetch", reply(200, { ok: true }));
    await expect(api("/api/x")).resolves.toEqual({ ok: true });
  });
});

describe("safeNext", () => {
  it("garde les chemins du site", () => expect(safeNext("/documents/1?x=1#h")).toBe("/documents/1?x=1#h"));
  it("refuse les tabulations et retours à la ligne qui mènent hors du site", () => {
    for (const bad of ["/\t/evil.com", "/\n/evil.com", "/\r/evil.com", "\t//evil.com"]) expect(safeNext(bad)).toBe("/");
  });
  it("refuse le reste", () => {
    for (const bad of ["//evil.com", "/\\evil.com","https://evil.com", null, ""]) expect(safeNext(bad)).toBe("/");
  });
});
