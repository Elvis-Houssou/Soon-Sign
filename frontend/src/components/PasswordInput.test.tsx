import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { PasswordInput } from "./PasswordInput";

it("l'œil affiche puis masque le mot de passe, sans envoyer le formulaire ni perdre la saisie", async () => {
  const submit = vi.fn();
  render(<form onSubmit={submit}><label htmlFor="pw">Mot de passe</label><PasswordInput id="pw" name="password" /></form>);
  const input = screen.getByLabelText("Mot de passe");
  await userEvent.type(input, "secret-1");
  expect(input).toHaveAttribute("type", "password");
  await userEvent.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
  expect(input).toHaveAttribute("type", "text");
  expect(input).toHaveValue("secret-1");
  await userEvent.click(screen.getByRole("button", { name: "Masquer le mot de passe" }));
  expect(input).toHaveAttribute("type", "password");
  expect(submit).not.toHaveBeenCalled();
});
