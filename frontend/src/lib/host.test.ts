import { describe, expect, it } from "vitest";
import { hostKind } from "./host";

describe("hostKind", () => {
  it("reconnaît une entreprise", () => {
    expect(hostKind("lesmetis.soonsign.com", "soonsign.com")).toEqual({ kind: "tenant", slug: "lesmetis" });
    expect(hostKind("LesMetis.localhost:3000", "soonsign.com")).toEqual({ kind: "tenant", slug: "lesmetis" });
  });
  it("reconnaît la console", () => {
    expect(hostKind("console.localhost:3000", "soonsign.com")).toEqual({ kind: "console" });
    expect(hostKind("console.soonsign.com", "soonsign.com")).toEqual({ kind: "console" });
  });
  it("adresse personnalisée d'une entreprise", () => {
    expect(hostKind("Signe.Emetis.com:443", "soonsign.com")).toEqual({ kind: "tenant" });
  });
  it("tout le reste est le site", () => {
    for (const h of ["soonsign.com", "app.soonsign.com", "www.soonsign.com", "localhost:3000", "a.b.soonsign.com", "127.0.0.1:3000", ""])
      expect(hostKind(h, "soonsign.com")).toEqual({ kind: "site" });
  });
});
