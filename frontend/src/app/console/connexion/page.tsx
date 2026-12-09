import { AuthFrame } from "@/components/AuthFrame";
import { ConsoleLogin } from "./ConsoleLogin";

export default function Page() {
  return (
    <AuthFrame tenant={null} subtitle="Console Soon">
      <h1>Connexion</h1>
      <ConsoleLogin />
    </AuthFrame>
  );
}
