"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PasswordInput } from "@/components/PasswordInput";
import { ErrorText, SubmitButton } from "@/components/ui";
import { api, messageOf, safeNext } from "@/lib/api";

export function LoginForm({ suite }: { suite: string | null }) {
  const router = useRouter();
  const [forgot, setForgot] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function login(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (pending) return;
    const f = new FormData(e.currentTarget);
    setPending(true);
    setError(null);
    try {
      await api("/api/auth/login", { method: "POST", json: { email: f.get("email"), password: f.get("password") } });
      router.replace(safeNext(suite));
      router.refresh();
    } catch (err) {
      setError(messageOf(err));
      setPending(false);
    }
  }

  async function ask(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (pending) return;
    const email = new FormData(e.currentTarget).get("email");
    setPending(true);
    setError(null);
    try {
      await api("/api/auth/forgot", { method: "POST", json: { email } });
      setSent(true);
    } catch (err) {
      setError(messageOf(err));
    }
    setPending(false);
  }

  if (forgot)
    return (
      <form onSubmit={ask} noValidate>
        <h1>Mot de passe oublié</h1>
        <p className="muted">Saisissez votre email : vous recevrez un lien pour choisir un nouveau mot de passe.</p>
        <div className="field">
          <label htmlFor="em">Email professionnel</label>
          <input className="input" id="em" name="email" type="email" autoComplete="username" required />
        </div>
        {sent && <p role="status">Si un compte existe pour cette adresse, un email vient d&apos;être envoyé.</p>}
        <ErrorText>{error}</ErrorText>
        <SubmitButton pending={pending} className="btn lg block">Recevoir un lien</SubmitButton>
        <button type="button" className="linkbtn" onClick={() => { setForgot(false); setSent(false); setError(null); }}>Retour à la connexion</button>
      </form>
    );

  return (
    <form onSubmit={login} noValidate>
      <h1>Connexion</h1>
      <div className="field">
        <label htmlFor="em">Email professionnel</label>
        <input className="input" id="em" name="email" type="email" autoComplete="username" required />
      </div>
      <div className="field">
        <label htmlFor="pw">Mot de passe</label>
        <PasswordInput id="pw" name="password" autoComplete="current-password" required />
      </div>
      <ErrorText>{error}</ErrorText>
      <div className="links"><button type="button" className="linkbtn" onClick={() => { setForgot(true); setError(null); }}>Mot de passe oublié ?</button></div>
      <SubmitButton pending={pending} className="btn lg block">Se connecter</SubmitButton>
      <p className="hint" style={{ textAlign: "center" }}>Pas encore d&apos;accès ? Demandez à l&apos;administrateur de votre entreprise de vous inviter.</p>
    </form>
  );
}
