"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { ErrorText, SubmitButton } from "@/components/ui";
import { api, messageOf } from "@/lib/api";

export function ConsoleLogin() {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (pending) return;
    const fd = new FormData(e.currentTarget);
    setPending(true);
    setError(null);
    try {
      await api("/api/console/login", { method: "POST", json: { email: fd.get("email"), password: fd.get("password") } });
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(messageOf(err));
      setPending(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      <div className="field"><label htmlFor="email">Email</label><input className="input" id="email" name="email" type="email" autoComplete="username" required /></div>
      <div className="field"><label htmlFor="password">Mot de passe</label><PasswordInput id="password" name="password" autoComplete="current-password" required /></div>
      <ErrorText>{error}</ErrorText>
      <SubmitButton pending={pending}>Se connecter</SubmitButton>
    </form>
  );
}
