"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { DomainState } from "@/lib/types";
import { copy, DnsLines, recordsText, Registrar, Steps } from "./Dns";

const URL = "/api/branding/domain";

/** The organisation's own address (signe.client.com): pick it, add one line, check. */
export function CustomDomain({ appName, onState }: { appName: string; onState?: (s: DomainState) => void }) {
  const [state, setState] = useState<DomainState | null>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [removing, setRemoving] = useState(false);

  const show = (s: DomainState) => { setState(s); onState?.(s); };
  useEffect(() => {
    api<DomainState>(URL).then((s) => { show(s); setValue(s.suggestion ?? ""); }, (e) => setError(messageOf(e)));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- once

  async function run(path: string, method: string, json: object | undefined, done: (s: DomainState) => string) {
    if (pending) return;
    setPending(true);
    setError(null);
    try {
      const s = await api<DomainState>(path, { method, json });
      show(s);
      toast(done(s));
    } catch (e) {
      setError(messageOf(e));
    }
    setPending(false);
  }

  if (!state) return error ? <ErrorText>{error}</ErrorText> : <div className="skel" aria-busy="true"><span className="sr">Chargement…</span><i /><i /><i /></div>;

  const { domain, status, record, platform_host: host } = state;
  const parent = domain?.split(".").slice(1).join(".") ?? "";
  const message = record && [
    "Bonjour,", "",
    `Merci d'ajouter cette ligne dans la zone DNS de ${parent}. Elle ouvre l'espace de signature ${appName} à l'adresse ${domain}. Le site web et la messagerie ne changent pas. Si la zone DNS est chez Cloudflare, laissez le proxy désactivé pour cette ligne.`, "",
    recordsText([record]),
  ].join("\n");

  return (
    <div className="stack">
      <div className="lead-in">
        <h2>L&apos;adresse de votre espace</h2>
        <p className="muted">C&apos;est ce que vos employés tapent pour se connecter, et ce que vos clients voient en haut de l&apos;écran quand ils signent.</p>
      </div>

      {status === "active" ? (
        <div className="win">
          <span className="tick"><Icon name="check" size={26} /></span>
          <div><b>{domain}</b><p>Votre espace a sa propre adresse. Les nouveaux liens de signature l&apos;utilisent, et {host} fonctionne toujours.</p></div>
          <a className="btn ghost small" href={`https://${domain}`} target="_blank" rel="noopener noreferrer">Ouvrir</a>
        </div>
      ) : (
        <div className="versus">
          <div><span className="small muted">Aujourd&apos;hui</span><span className="urlbar"><Icon name="lock" size={14} />{host}</span></div>
          <Icon name="arrow" size={20} />
          <div className="next"><span className="small muted">Avec votre nom</span><span className="urlbar"><Icon name="lock" size={14} />{domain ?? (value.trim() || "signe.votre-entreprise.com")}</span></div>
        </div>
      )}

      {!state.available ? (
        <p className="locked"><Icon name="lock" size={18} /><span><b>Inclus dans Business et Entreprise.</b> Contactez Soon Sign pour changer de plan.</span></p>
      ) : !state.open ? (
        <p className="locked"><Icon name="lock" size={18} /><span><b>Bientôt disponible.</b> Contactez Soon Sign pour être prévenu.</span></p>
      ) : status === "none" ? (
        <form className="field" onSubmit={(e) => { e.preventDefault(); run(URL, "POST", { domain: value }, () => "Adresse enregistrée. Il reste une ligne à ajouter."); }}>
          <label htmlFor="cdomain">Quelle adresse voulez-vous ?</label>
          <div className="row grow">
            <input className="input" id="cdomain" inputMode="url" autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={300}
              placeholder="signe.votre-entreprise.com" value={value} onChange={(e) => setValue(e.target.value)} />
            <button type="submit" className="btn" disabled={pending || !value.trim()}>Utiliser cette adresse</button>
          </div>
          <p className="hint">Prenez l&apos;adresse de votre site ou de vos emails et ajoutez un mot devant : signe, documents, contrats… Votre site web ne change pas.</p>
        </form>
      ) : status === "pending" && record && (
        <Steps steps={[
          { title: `Adresse choisie : ${domain}`, state: "done" },
          { title: `Ajoutez cette ligne dans les réglages de ${parent}`, state: "now", children: <>
            <DnsLines records={[record]} />
            <p className="hint">Si le nom complet est demandé, écrivez {domain}.</p>
            <Registrar domain={parent} />
            <button type="button" className="btn ghost" onClick={() => copy(message!, "Message copié")}><Icon name="copy" size={16} />Copier le message pour l&apos;informaticien</button>
          </> },
          { title: "Vérifiez", state: "now", children: <>
            <p className="muted">C&apos;est souvent prêt en moins d&apos;une heure. Soon Sign vérifie aussi chaque jour : vous pouvez fermer cette page. En attendant, {host} continue de fonctionner.</p>
            <button type="button" className="btn" disabled={pending} aria-busy={pending || undefined}
              onClick={() => run(`${URL}/check`, "POST", undefined, (s) => s.status === "active" ? "Votre adresse est active" : "Pas encore prête. Réessayez plus tard.")}>Vérifier maintenant</button>
          </> },
        ]} />
      )}
      <ErrorText>{removing ? null : error}</ErrorText>
      {domain && <button type="button" className="btn quiet small undo" onClick={() => setRemoving(true)}>Retirer cette adresse</button>}

      <Dialog open={removing} onClose={() => setRemoving(false)} title={`Retirer ${domain ?? "cette adresse"} ?`}>
        <p>Votre espace revient à {host}. {status === "active" && `Les liens déjà envoyés avec ${domain} ne s'ouvriront plus.`}</p>
        <p className="muted small">Pensez à supprimer aussi la ligne ajoutée dans les réglages de {parent}.</p>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn ghost" onClick={() => setRemoving(false)}>Garder</button>
          <button type="button" className="btn danger" disabled={pending} onClick={() => { setRemoving(false); run(URL, "DELETE", undefined, () => "Adresse retirée"); }}>Retirer</button>
        </div>
      </Dialog>
    </div>
  );
}
