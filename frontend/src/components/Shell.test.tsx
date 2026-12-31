import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Shell, initials } from "./Shell";

let path = "/coffre-fort";
vi.mock("next/navigation", () => ({ usePathname: () => path }));

const tenant = { app_name: "Les Métis Sign", color: "#0F6B4F", mono: "LM", logo_url: null };
const me = (role: "admin" | "member") => ({ id: "1", email: "a@b.ci", full_name: "Aïcha Kouassi", role, sms: "off" as const, whatsapp: "off" as const });

describe("Shell", () => {
  it("un membre ne voit ni Équipe ni Marque", () => {
    render(<Shell me={me("member")} tenant={tenant}>x</Shell>);
    expect(screen.queryByRole("link", { name: "Équipe" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Marque" })).toBeNull();
    expect(screen.getByText("Membre")).toBeInTheDocument();
  });
  it("un administrateur voit tout, lien actif marqué", () => {
    render(<Shell me={me("admin")} tenant={tenant}>x</Shell>);
    expect(screen.getByRole("link", { name: "Équipe" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Marque" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Coffre-fort" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Tableau de bord" })).not.toHaveAttribute("aria-current");
  });
  it("initiales", () => expect(initials("Aïcha  Kouassi Yao")).toBe("AK"));
});
