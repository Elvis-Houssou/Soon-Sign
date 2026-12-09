import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { Shell } from "@/components/Shell";
import { getMe, getTenant } from "@/lib/server";

export default async function EspaceLayout({ children }: { children: React.ReactNode }) {
  const [me, tenant] = await Promise.all([getMe(), getTenant()]);
  if (!tenant) notFound();
  if (!me) redirect(`/connexion?suite=${encodeURIComponent((await headers()).get("x-ss-path") ?? "/")}`);
  return <Shell me={me} tenant={tenant}>{children}</Shell>;
}
