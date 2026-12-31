import { describe, expect, it } from "vitest";
import { hostKind } from "./host";

describe("hostKind", () => {
  it("reconnaît une entreprise", () => {
    expect(hostKind("lesmetis.soonsign.ci", "soonsign.ci")).toEqual({ kind: "tenant", slug: "lesmetis" });
    expect(hostKind("LesMetis.localhost:3000", "soonsign.ci")).toEqual({ kind: "tenant", slug: "lesmetis" });
  });
  it("reconnaît la console", () => {
    expect(hostKind("console.localhost:3000", "soonsign.ci")).toEqual({ kind: "console" });
    expect(hostKind("console.soonsign.ci", "soonsign.ci")).toEqual({ kind: "console" });
  });
  it("adresse personnalisée d'une entreprise", () => {
    expect(hostKind("Signe.Emetis.com:443", "soonsign.ci")).toEqual({ kind: "tenant" });
  });
  it("tout le reste est le site", () => {
    for (const h of ["soonsign.ci", "app.soonsign.ci", "www.soonsign.ci", "localhost:3000", "a.b.soonsign.ci", "127.0.0.1:3000", ""])
      expect(hostKind(h, "soonsign.ci")).toEqual({ kind: "site" });
  });
});
