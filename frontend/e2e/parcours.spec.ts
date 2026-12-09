import path from "node:path";
import { devices, expect, test } from "@playwright/test";

const slug = () => process.env.E2E_SLUG!;
const origin = () => `http://${slug()}.localhost:3000`;
const PDF = path.resolve(__dirname, "../../backend/tests/fixtures/letter_2p.pdf");

test("envoyer un document, le signer sur mobile, retrouver le document signé", async ({ page, browser }) => {
  const title = `Contrat e2e ${Date.now()}`;

  // Connexion
  await page.goto(`${origin()}/connexion`);
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Mot de passe").fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: "Nouveau document" }).first().click();

  // 1. Document : import, titre, pages inversées
  await page.getByLabel("Importer un fichier").setInputFiles(PDF);
  await page.getByLabel("Titre du document").fill(title);
  await page.getByRole("button", { name: "Continuer" }).click();
  await page.getByRole("button", { name: "Descendre la page 1" }).click();
  await page.getByRole("button", { name: "Continuer" }).click();

  // 2. Signataires
  await page.getByLabel("Nom").first().fill("Awa Koné");
  await page.getByLabel("Email").first().fill("awa@e2e.test");
  await page.getByRole("radio", { name: "Simple" }).or(page.getByRole("button", { name: "Simple" })).click();
  await page.getByRole("button", { name: "Continuer" }).click();

  // 3. Emplacement (automatique), 4. Envoi
  await page.getByRole("button", { name: "Continuer" }).click();
  await page.getByRole("button", { name: "Envoyer" }).click();
  await expect(page.getByText("Document envoyé")).toBeVisible();
  const signUrl = new URL(await page.getByLabel("Lien de signature de Awa Koné").inputValue());

  // Signature sur mobile
  const mobile = await browser.newContext({ ...devices["Pixel 7"] });
  const s = await mobile.newPage();
  await s.goto(`${origin()}${signUrl.pathname}`);
  await s.getByRole("button", { name: "Passer et signer" }).click();
  await s.getByRole("checkbox", { name: /Lu et approuvé/ }).check();
  await s.getByRole("tab", { name: "Écrire" }).click();
  await s.getByLabel("Nom complet").fill("Awa Koné");
  await s.getByLabel("Fait à").fill("Abidjan");
  await s.getByRole("button", { name: "Signer le document" }).click();
  await expect(s.getByRole("heading", { name: "Document signé" })).toBeVisible({ timeout: 60_000 });
  await mobile.close();

  // Retour côté entreprise
  await page.goto(`${origin()}/`);
  const row = page.getByRole("row", { name: new RegExp(title) });
  await expect(row).toContainText("Terminé");
  await row.getByRole("link", { name: new RegExp(title) }).click();
  const dl = page.getByRole("link", { name: "Télécharger le document signé" });
  const href = await dl.getAttribute("href");
  const type = await page.evaluate(async (h) => (await fetch(h!)).headers.get("content-type"), href);
  expect(type).toContain("application/pdf");
});
