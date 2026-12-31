"use client";

import { useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText, SubmitButton } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import { PLANS, type PlanId } from "../plans";

/** Opens a real space, free for 30 days; the activation link goes to the email given here. */
export function TrialForm({ initial }: { initial: PlanId }) {
  const [f, setF] = useState({ company: "", full_name: "", email: "", phone: "", plan: initial });
  const [pending, setPending] = useState(false);
  const busy = useRef(false); // state is too slow for a double click
  const [error, setError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const quote = f.plan === "enterprise";
  const set = (k: "company" | "full_name" | "email" | "phone") => ({ value: f[k], required: true, onChange: (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value }) });

  async function submit() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try {
      setSentTo((await api<{ email: string }>("/api/trial", { method: "POST", json: f })).email);
    } catch (e) {
      setError(messageOf(e));
    }
    busy.current = false;
    setPending(false);
  }

  return <>
    <div>
      <h1>{quote ? "Parlons de votre projet" : "Essayez Soon Sign pendant 30 jours"}</h1>
      <p className="lead">{quote ? "Nous vous rappelons pour préparer votre devis. En attendant, votre espace est ouvert et gratuit pendant 30 jours."
        : "Un espace complet au nom de votre entreprise. Gratuit, sans carte bancaire et sans engagement."}</p>
      <ol className="next">
        <li>Vous remplissez ce formulaire.</li>
        <li>Vous recevez un email pour choisir votre mot de passe.</li>
        <li>Vous envoyez votre premier document à signer.</li>
      </ol>
    </div>
    {sentTo ? (
      <div className="panel done" role="status">
        <span className="tick"><Icon name="check" size={26} /></span>
        <h2>Regardez vos emails</h2>
        <p>Nous avons écrit à <b>{sentTo}</b>. Ouvrez le lien pour entrer dans votre espace : il est valable 7 jours.</p>
        <p className="muted small">Rien reçu après quelques minutes ? Regardez dans les courriers indésirables, ou vérifiez l&apos;adresse.</p>
        <button type="button" className="btn ghost" onClick={() => setSentTo(null)}>Corriger ou renvoyer</button>
      </div>
    ) : (
      <form className="panel stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <fieldset className="plan-pick"><legend>Offre à essayer</legend>
          {PLANS.map((p) => (
            <label key={p.id} className="choice"><input type="radio" className="sr" name="plan" checked={f.plan === p.id} onChange={() => setF({ ...f, plan: p.id })} />
              {p.name}<small>{p.per ? `${p.price} FCFA` : p.price}</small></label>
          ))}
        </fieldset>
        <div className="field"><label htmlFor="company">Nom de l&apos;entreprise</label>
          <input className="input" id="company" maxLength={100} autoComplete="organization" {...set("company")} /></div>
        <div className="field"><label htmlFor="name">Votre nom</label>
          <input className="input" id="name" maxLength={100} autoComplete="name" {...set("full_name")} /></div>
        <div className="field"><label htmlFor="email">Email professionnel</label>
          <input className="input" id="email" type="email" maxLength={254} autoComplete="email" {...set("email")} />
          <span className="hint">Le lien pour entrer dans votre espace y sera envoyé.</span></div>
        <div className="field"><label htmlFor="phone">Téléphone</label>
          <input className="input" id="phone" type="tel" maxLength={40} autoComplete="tel" placeholder="07 00 00 00 00" {...set("phone")} /></div>
        <ErrorText>{error}</ErrorText>
        <SubmitButton pending={pending} className="btn lg">{pending ? "Ouverture de votre espace…" : quote ? "Demander un devis" : "Ouvrir mon espace"}</SubmitButton>
        {!quote && <p className="hint">Après 30 jours, vous choisissez de continuer ou non. Rien n&apos;est prélevé.</p>}
      </form>
    )}
  </>;
}
