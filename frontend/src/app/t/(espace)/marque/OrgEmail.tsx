"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { OrgEmailState } from "@/lib/types";
import { copy, DnsLines, recordsText, Registrar, Steps } from "./Dns";

const URL = "/api/branding/email";

/** One field is enough: replies go to it at once. Sending from it is optional and explained step by step. */
export function OrgEmail({ appName, onState }: { appName: string; onState?: (s: OrgEmailState) => void }) {
  const [state, setState] = useState<OrgEmailState | null>(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const show = (s: OrgEmailState) => { setState(s); setEmail(s.email ?? ""); onState?.(s); };
  useEffect(() => { api<OrgEmailState>(URL).then(show, (e) => setError(messageOf(e))); }, []); // eslint-disable-line react-hooks/exhaustive-deps -- once

  async function run(path: string, method: string, json: object | undefined, done: (s: OrgEmailState) => string) {
    if (pending) return;
    setPending(true);
    setError(null);
    try {
      const s = await api<OrgEmailState>(path, { method, json });
      show(s);
      toast(done(s));
    } catch (e) {
      setError(messageOf(e));
    }
    setPending(false);
  }

  const save = () => run(URL, "PUT", { email: email.trim(), staff: state?.staff ?? false }, () => "Email enregistré");
  const choose = (staff: boolean) => run(URL, "PUT", { email: state?.email, staff }, () => "Choix enregistré");
  const activate = () => run(`${URL}/domain`, "POST", undefined, (s) =>
    s.sending === "active" ? "C'est validé" : state?.sending === "off" ? "Lignes prêtes à copier" : "Pas encore validé. Réessayez plus tard.");

  if (!state) return error ? <ErrorText>{error}</ErrorText> : <div className="skel" aria-busy="true"><span className="sr">Chargement…</span><i /><i /><i /></div>;

  const { sending, staff, records } = state;
  const domain = state.email?.split("@")[1] ?? "";
  const active = sending === "active", ready = records.length > 0;
  const message = [
    "Bonjour,", "",
    `Merci d'ajouter ces lignes dans la zone DNS du nom de domaine ${domain}. Elles autorisent ${appName} à envoyer des emails depuis les adresses en @${domain}. Votre messagerie actuelle ne change pas. Si la zone DNS est chez Cloudflare, laissez le proxy désactivé pour ces lignes.`, "",
    recordsText(records),
  ].join("\n");

  return (
    <div className="stack">
      <div className="lead-in">
        <h2>Les emails de votre entreprise</h2>
        <p className="muted">Choisissez l&apos;adresse qui envoie vos documents et celle qui reçoit les réponses.</p>
      </div>

      <dl className="now">
        <div><dt>Vos emails partent de</dt><dd>{!active ? state.platform_email : staff ? `l'adresse de chaque employé en @${domain}` : state.email}</dd></div>
        <div><dt>Les réponses arrivent à</dt><dd>{staff || !state.email ? "l'employé qui a envoyé le document" : state.email}</dd></div>
      </dl>

      {!state.available ? (
        <p className="locked"><Icon name="lock" size={18} /><span><b>Inclus dans Business et Entreprise.</b> Contactez Soon Sign pour utiliser les adresses de votre entreprise.</span></p>
      ) : (
        <>
          <form className="field" onSubmit={(e) => { e.preventDefault(); save(); }}>
            <label htmlFor="oemail">Adresse email de l&apos;entreprise</label>
            <div className="row grow">
              <input className="input" id="oemail" type="email" maxLength={254} placeholder="secretariat@votre-entreprise.ci" value={email} onChange={(e) => setEmail(e.target.value)} />
              <button type="submit" className="btn" disabled={pending || email.trim().toLowerCase() === (state.email ?? "")}>Enregistrer l&apos;email</button>
            </div>
          </form>

          {state.email && (
            <fieldset disabled={pending}>
              <legend>Quand un employé envoie un document, quelle adresse utiliser ?</legend>
              <div className="duo">
                <label className="radio">
                  <input type="radio" name="staff" checked={!staff} onChange={() => choose(false)} />
                  <span><b>L&apos;adresse de l&apos;entreprise</b><span className="muted small">Toutes les réponses arrivent à {state.email}, même si un employé est absent.</span></span>
                </label>
                <label className="radio">
                  <input type="radio" name="staff" checked={staff} onChange={() => choose(true)} />
                  <span><b>L&apos;adresse de chaque employé</b><span className="muted small">Celle avec laquelle il se connecte. Il reçoit directement les réponses.</span></span>
                </label>
              </div>
              {staff && <p className="hint">{sending === "public" ? "Les emails partent de l'adresse de Soon Sign." : `Si l'adresse d'un employé ne se termine pas par @${domain}, l'email part de l'adresse de l'entreprise.`} Les codes de vérification utilisent toujours l&apos;adresse de l&apos;entreprise.</p>}
            </fieldset>
          )}

          {active ? (
            <div className="win">
              <span className="tick"><Icon name="check" size={26} /></span>
              <div><b>Autorisé</b><p>Toutes les adresses en @{domain} peuvent envoyer. Il n&apos;y a rien d&apos;autre à faire.</p></div>
            </div>
          ) : (
            <div className="stack option">
              <div>
                <h3>Envoyer depuis votre propre adresse <span className="muted">(facultatif)</span></h3>
                <p className="muted">Sans cette étape, tout fonctionne : vos emails partent de {state.platform_email}, au nom de «&nbsp;{appName}&nbsp;».</p>
              </div>
              {sending === "none" && <p className="hint">Pour commencer, enregistrez ci-dessus une adresse à votre nom, comme secretariat@votre-entreprise.ci. Une adresse Gmail ou Yahoo peut seulement recevoir les réponses.</p>}
              {sending === "public" && <p className="hint">{state.email} peut recevoir les réponses, mais pas envoyer. Il faut une adresse à votre nom, comme secretariat@votre-entreprise.ci.</p>}
              {(sending === "off" || sending === "pending") && (
                <Steps steps={[
                  { title: ready ? "Lignes d'autorisation prêtes" : "Affichez les lignes d'autorisation", state: ready ? "done" : "now", children: <>
                    <p className="muted">Elles autorisent Soon Sign à envoyer au nom de {domain}. C&apos;est à faire une seule fois pour toute l&apos;entreprise, et votre messagerie ne change pas.</p>
                    <button type="button" className="btn" disabled={pending} onClick={activate}>Afficher les lignes</button>
                  </> },
                  { title: `Ajoutez-les dans les réglages de ${domain}`, state: ready ? "now" : "later", children: <>
                    <DnsLines records={records} />
                    <Registrar domain={domain} />
                    <button type="button" className="btn ghost" onClick={() => copy(message, "Message copié")}><Icon name="copy" size={16} />Copier le message pour l&apos;informaticien</button>
                  </> },
                  { title: "Vérifiez", state: ready ? "now" : "later", children: <>
                    <p className="muted">La validation prend souvent moins d&apos;une heure, parfois jusqu&apos;à trois jours. Soon Sign vérifie aussi chaque jour : vous pouvez fermer cette page.</p>
                    <button type="button" className="btn" disabled={pending} aria-busy={pending || undefined} onClick={activate}>Vérifier maintenant</button>
                  </> },
                ]} />
              )}
            </div>
          )}
        </>
      )}
      <ErrorText>{error}</ErrorText>
    </div>
  );
}
