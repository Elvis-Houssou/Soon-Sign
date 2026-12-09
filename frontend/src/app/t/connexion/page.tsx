import { AuthFrame } from "@/components/AuthFrame";
import { getTenant } from "@/lib/server";
import { LoginForm } from "./LoginForm";

export default async function Connexion({ searchParams }: { searchParams: Promise<{ suite?: string }> }) {
  const [tenant, { suite }] = await Promise.all([getTenant(), searchParams]);
  return (
    <AuthFrame tenant={tenant}>
      <LoginForm suite={suite ?? null} />
    </AuthFrame>
  );
}
