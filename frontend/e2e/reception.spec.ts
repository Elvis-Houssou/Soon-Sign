import path from "node:path";
import { devices, expect, test } from "@playwright/test";

const slug = () => process.env.E2E_SLUG!;
const origin = () => `http://${slug()}.localhost:3000`;
const PDF = path.resolve(__dirname, "../../backend/tests/fixtures/letter_2p.pdf");

test("accusé de réception par lien WhatsApp : numéro vérifié, réception signée, document lisible ensuite", async ({ page, browser }) => {
  const title = `Convocation e2e ${Date.now()}`;

  await page.goto(`${origin()}/connexion`);
  await page.getByLabel("Email").fill(process.env.E2E_EMAIL!);
  await page.getByLabel("Mot de passe", { exact: true }).fill(process.env.E2E_PASSWORD!);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: "Nouveau document" }).first().click();

  await page.getByLabel("Importer un fichier").setInputFiles(PDF);
  await page.getByLabel("Titre du document").fill(title);
  await page.getByRole("button", { name: "Continuer" }).click();
  await page.getByRole("button", { name: "Continuer" }).click();

  // Destinataire sans email, lien par WhatsApp, niveau avancé (identité vérifiée), accusé de réception
  await page.getByLabel("Nom").first().fill("Awa Traoré");
  await page.getByText("Par WhatsApp", { exact: true }).click();
  await page.getByText("Par email", { exact: true }).click();
  await page.getByLabel("Numéro WhatsApp").first().fill("+225 07 01 02 03 04");
  await page.getByRole("radio", { name: /Accusé de réception/ }).check({ force: true });
  await page.getByRole("button", { name: "Continuer" }).click();
  await page.getByRole("button", { name: "Continuer" }).click();
  await expect(page.getByText("Accusé de réception")).toBeVisible();
  await page.getByRole("button", { name: "Envoyer" }).click();
  await expect(page.getByText("Document envoyé")).toBeVisible();
  const signUrl = new URL(await page.getByLabel("Lien de signature de Awa Traoré").inputValue());

  const mobile = await browser.newContext({ ...devices["Pixel 7"] });
  const s = await mobile.newPage();
  await s.goto(`${origin()}${signUrl.pathname}`);
  await expect(s.getByRole("heading", { name: "Confirmez que vous êtes Awa Traoré" })).toBeVisible();
  await s.getByLabel("Votre numéro de téléphone").fill("01 02 03 04 05");
  await s.getByRole("button", { name: "Ouvrir le document" }).click();
  await expect(s.getByText(/Ce numéro ne correspond pas/)).toBeVisible();
  await s.getByLabel("Votre numéro de téléphone").fill("07 01 02 03 04");
  await s.getByRole("button", { name: "Ouvrir le document" }).click();

  await expect(s.getByText(`vous a envoyé « ${title} »`, { exact: false })).toBeVisible();
  await expect(s.getByRole("button", { name: "Refuser" })).toHaveCount(0);
  await s.getByRole("button", { name: "Accuser réception" }).click();
  await s.getByRole("checkbox", { name: /J'ai bien reçu ce document/ }).check();
  await s.getByRole("tab", { name: "Écrire" }).click();
  await s.getByLabel("Fait à").fill("Abidjan");
  await s.getByRole("dialog").getByRole("button", { name: "Accuser réception" }).click();
  await expect(s.getByText(/Réception confirmée/)).toBeVisible({ timeout: 60_000 });
  const href = await s.getByRole("link", { name: "Télécharger mon exemplaire" }).getAttribute("href");
  const type = await s.evaluate(async (h) => (await fetch(h!)).headers.get("content-type"), href);
  expect(type).toContain("application/pdf");
  await mobile.close();

  // Côté entreprise : terminé, pastille signée, mode affiché sur la fiche
  await page.goto(`${origin()}/`);
  const row = page.getByRole("row", { name: new RegExp(title) });
  await expect(row).toContainText("Terminé");
  await expect(row.getByText(/Awa Traoré : signé le/)).toBeAttached();
  await row.getByRole("link", { name: new RegExp(title) }).click();
  await expect(page.getByText("Accusé de réception").first()).toBeVisible();
  await expect(page.getByText(/a prouvé son identité avec son numéro de téléphone/)).toBeVisible();
});
