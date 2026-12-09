import { Vault } from "./Vault";

export default async function Page({ searchParams }: { searchParams: Promise<{ dossier?: string; vue?: string }> }) {
  const { dossier, vue } = await searchParams;
  return <Vault dossier={dossier ?? null} vue={vue ?? null} />;
}
