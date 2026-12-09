import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Logo } from "./Logo";

const base = { app_name: "Les Métis Sign", color: "#0F6B4F", mono: "LM" };

describe("Logo", () => {
  it("affiche le logo importé", () => {
    render(<Logo tenant={{ ...base, logo_url: "/api/branding/logo?v=ab12" }} />);
    expect(screen.getByRole("img")).toHaveAttribute("src", "/api/branding/logo?v=ab12");
    expect(screen.getByRole("img")).toHaveAttribute("alt", "Les Métis Sign");
  });
  it("sinon le monogramme aux couleurs de l'entreprise", () => {
    const { container } = render(<Logo tenant={{ ...base, logo_url: null }} />);
    expect(container.querySelector("text")).toHaveTextContent("LM");
    expect(container.querySelector("circle")).toHaveAttribute("fill", "#0F6B4F");
  });
});
