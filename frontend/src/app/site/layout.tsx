import type { Metadata } from "next";
import { SITE_URL } from "@/lib/site";

const title = "Soon Sign : signature électronique en Côte d'Ivoire";
const description = "Faites signer vos contrats en ligne, depuis un téléphone ou un ordinateur, avec un certificat de preuve. Pour les entreprises en Côte d'Ivoire.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL), title, description,
  openGraph: { title, description, url: "/", siteName: "Soon Sign", locale: "fr_CI", type: "website" },
  twitter: { card: "summary_large_image" },
};

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return children;
}
