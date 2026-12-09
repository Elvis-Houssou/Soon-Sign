import { AuthFrame } from "@/components/AuthFrame";
import { getTenant } from "@/lib/server";
import { PasswordForm } from "../../PasswordForm";

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  const [tenant, { token }] = await Promise.all([getTenant(), params]);
  return (
    <AuthFrame tenant={tenant}>
      <PasswordForm token={token} title="Bienvenue : choisissez votre mot de passe" />
    </AuthFrame>
  );
}
