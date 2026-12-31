import type { Metadata } from "next";
import { SoonSymbol } from "@/components/Logo";
import { PLANS } from "../plans";
import { TrialForm } from "./TrialForm";

export const metadata: Metadata = { title: "Essai gratuit de Soon Sign", description: "Ouvrez l'espace de signature de votre entreprise, gratuit pendant 30 jours.", robots: { index: false } };

export default async function Page({ searchParams }: { searchParams: Promise<{ plan?: string | string[] }> }) {
  const { plan } = await searchParams;
  return (
    <div className="trial">
      <header><a className="brand" href="/"><SoonSymbol size={36} />soon sign</a><a className="btn quiet" href="/#tarifs">Comparer les offres</a></header>
      <main><TrialForm initial={PLANS.find((p) => p.id === plan)?.id ?? "business"} /></main>
    </div>
  );
}
