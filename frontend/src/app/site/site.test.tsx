import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Site from "./page";

const gsapCalls = vi.hoisted(() => vi.fn());
vi.mock("gsap", () => {
  const tl = { from: () => tl, to: () => tl, progress: () => tl, kill: () => undefined };
  return { default: { timeline: (...a: unknown[]) => { gsapCalls(...a); return tl; }, set: gsapCalls, killTweensOf: gsapCalls } };
});

vi.mock("./SiteMotion", () => ({ SiteMotion: () => null }));

function motion(reduce: boolean) {
  window.matchMedia = vi.fn().mockReturnValue({ matches: reduce, addEventListener() {}, removeEventListener() {} }) as never;
}

beforeEach(() => { gsapCalls.mockReset(); motion(false); });
afterEach(() => vi.unstubAllEnvs());

describe("page d'accueil", () => {
  it("contenu de la maquette", () => {
    vi.stubEnv("NEXT_PUBLIC_CONTACT_EMAIL", "contact@soonsign.com");
    render(<Site />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Faites signer vos documents, même depuis un téléphone.");
    const steps = within(screen.getByRole("list", { name: "Les trois étapes" })).getAllByRole("listitem");
    expect(steps.map((s) => s.querySelector("h3")?.textContent)).toEqual(["Scannez ou importez", "Envoyez", "Recevez le document signé"]);
    for (const p of ["Starter", "Business", "Entreprise"]) expect(screen.getByRole("heading", { name: p, level: 3 })).toBeInTheDocument();
    expect(screen.getByText("La signature électronique est-elle valable en Côte d'Ivoire ?").closest("details")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Demander une démo par email" }).getAttribute("href")).toMatch(/^mailto:contact@soonsign\.com/);
  });

  it("chaque offre montre qu'elle contient les précédentes", () => {
    render(<Site />);
    const plan = (n: string) => screen.getByRole("heading", { name: n, level: 3 }).closest(".plan")!;
    expect(plan("Starter")).not.toHaveTextContent("et en plus");
    expect(plan("Business")).toHaveTextContent(/Tout Starter.*et en plus.*Codes par SMS ou WhatsApp/);
    expect(plan("Entreprise")).toHaveTextContent(/Tout Starter.*Tout Business.*et en plus/);
  });

  it("commencer l'essai mène au formulaire, avec l'offre choisie", () => {
    render(<Site />);
    expect(screen.getByRole("link", { name: "Commencer l'essai, offre Starter" })).toHaveAttribute("href", "/essai?plan=starter");
    expect(screen.getByRole("link", { name: "Demander un devis, offre Entreprise" })).toHaveAttribute("href", "/essai?plan=enterprise");
    for (const a of screen.getAllByRole("link", { name: "Commencer l'essai" })) expect(a).toHaveAttribute("href", "/essai");
  });

  it("chaque avantage se déplie sur une explication", () => {
    render(<Site />);
    const adv = screen.getByText("Votre propre adresse").closest("details")!;
    expect(adv).toHaveTextContent(/signe\.votre-entreprise\.com/);
    expect(adv).not.toHaveAttribute("open");
  });

  it("sans adresse de contact, pas de lien mailto", () => {
    vi.stubEnv("NEXT_PUBLIC_CONTACT_EMAIL", "");
    const { container } = render(<Site />);
    expect(container.querySelector('a[href^="mailto:"]')).toBeNull();
  });

  it("une animation du héros, sauf si l'utilisateur réduit les animations", () => {
    render(<Site />);
    expect(gsapCalls).toHaveBeenCalled();
    gsapCalls.mockReset();
    motion(true);
    render(<Site />);
    expect(gsapCalls).not.toHaveBeenCalled();
  });

  it("démo marque blanche", async () => {
    render(<Site />);
    const demo = screen.getByLabelText("Aperçu de la marque");
    expect(demo).toHaveTextContent("Les Métis Sign");
    await userEvent.click(screen.getByRole("button", { name: "Koné & Associés" }));
    expect(demo).toHaveTextContent("sign.cabinet-kone.ci");
  });
});
