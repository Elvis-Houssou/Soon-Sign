import { describe, expect, it } from "vitest";
import { docStatus, signerStatusLabel } from "./status";

describe("statuts", () => {
  it("document", () => {
    expect(docStatus("draft", 0)).toEqual({ label: "Brouillon", cls: "b-brouillon" });
    expect(docStatus("sent", 0)).toEqual({ label: "Envoyé", cls: "b-envoye" });
    expect(docStatus("sent", 1)).toEqual({ label: "Signé partiellement", cls: "b-partiel" });
    expect(docStatus("completed", 2)).toEqual({ label: "Terminé", cls: "b-termine" });
    expect(docStatus("refused", 0)).toEqual({ label: "Refusé", cls: "b-refuse" });
    expect(docStatus("expired", 0)).toEqual({ label: "Expiré", cls: "b-expire" });
    expect(docStatus("cancelled", 0)).toEqual({ label: "Annulé", cls: "b-expire" });
  });
  it("signataire", () => {
    expect(["pending", "notified", "opened", "signed", "refused"].map(signerStatusLabel))
      .toEqual(["En attente", "Envoyé", "Ouvert", "Signé", "Refusé"]);
  });
});
