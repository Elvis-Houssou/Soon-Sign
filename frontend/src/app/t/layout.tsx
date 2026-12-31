import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { monogramDataUrl } from "@/components/Logo";
import { getTenant } from "@/lib/server";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTenant();
  // Client spaces and signing links never belong in search results.
  const robots = { index: false, follow: false };
  if (!t) return { robots };
  return { robots, title: t.app_name, icons: { icon: t.logo_url ?? monogramDataUrl(t) } };
}

export default async function TenantLayout({ children }: { children: React.ReactNode }) {
  const t = await getTenant();
  if (!t) notFound();
  return <div style={{ "--brand": t.color } as React.CSSProperties}>{children}</div>;
}
