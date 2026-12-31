"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { ErrorText, SubmitButton, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";

/** Invitation and reset links: choose a password, then log in. */
export function PasswordForm({ token, title }: { token: string; title: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (pending) return;
    const f = new FormData(e.currentTarget);
    const password = String(f.get("password"));
    if (password.length < 10) return setError("Le mot de passe doit contenir au moins 10 caractères.");
    if (password !== f.get("confirm")) return setError("Les deux mots de passe ne correspondent pas.");
    setPending(true);
    setError(null);
    try {
      await api("/api/auth/set-password", { method: "POST", json: { token, password } });
      toast("Mot de passe enregistré. Connectez-vous.");
      router.replace("/connexion");
    } catch (err) {
      setError(messageOf(err));
      setExpired(true);
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <h1>{title}</h1>
      <div className="field">
        <label htmlFor="pw">Nouveau mot de passe</label>
        <PasswordInput id="pw" name="password" autoComplete="new-password" minLength={10} required />
        <span className="hint">Au moins 10 caractères.</span>
      </div>
      <div className="field">
        <label htmlFor="pw2">Confirmez le mot de passe</label>
        <PasswordInput id="pw2" name="confirm" autoComplete="new-password" required />
      </div>
      <ErrorText>{error}</ErrorText>
      {expired && <a href="/connexion">Demander un nouveau lien</a>}
      <SubmitButton pending={pending} className="btn lg block">Enregistrer le mot de passe</SubmitButton>
    </form>
  );
}
