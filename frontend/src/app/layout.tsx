import type { Metadata } from "next";
import { Mrs_Saint_Delafield, Schibsted_Grotesk } from "next/font/google";
import "@/styles/globals.css";

const ui = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-ui", weight: ["400", "500", "600", "700", "800"] });
const script = Mrs_Saint_Delafield({ subsets: ["latin"], variable: "--font-script", weight: "400" });

export const metadata: Metadata = { title: "Soon Sign" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={`${ui.variable} ${script.variable}`}>
      <body>{children}</body>
    </html>
  );
}
