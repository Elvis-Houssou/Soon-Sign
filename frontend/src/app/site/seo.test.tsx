import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import robots from "../robots";
import sitemap from "../sitemap";
import { metadata as consoleMeta } from "../console/layout";
import Site from "./page";

vi.mock("./SiteMotion", () => ({ SiteMotion: () => null }));
vi.mock("./HeroDemo", () => ({ HeroDemo: () => null }));
vi.mock("@/lib/server", () => ({ getTenant: async () => ({ app_name: "Emetis", color: "#123456", mono: "EM", logo_url: null }) }));

describe("référencement", () => {
  it("les données lues par Google portent les prix affichés", () => {
    const { container } = render(<Site />);
    const data = JSON.parse(container.querySelector('script[type="application/ld+json"]')!.textContent!);
    const app = data["@graph"].find((n: { "@type": string }) => n["@type"] === "SoftwareApplication");
    expect(app.offers.map((o: { price: string }) => o.price)).toEqual(["25000", "75000"]);
  });

  it("robots.txt annonce le plan du site", () => {
    expect(robots().sitemap).toBe("https://soonsign.com/sitemap.xml");
    expect(sitemap().map((p) => p.url)).toEqual(["https://soonsign.com"]);
  });

  it("la console et les espaces clients restent hors de Google, avec leur propre icône", async () => {
    const { generateMetadata } = await import("../t/layout");
    expect(consoleMeta.robots).toEqual({ index: false });
    const tenant = await generateMetadata();
    expect(tenant.robots).toEqual({ index: false, follow: false });
    expect((tenant.icons as { icon: string }).icon).toMatch(/^data:image\/svg\+xml/);
  });
});
