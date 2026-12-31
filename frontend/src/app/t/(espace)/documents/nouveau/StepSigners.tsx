"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText } from "@/components/ui";
import { moved, useReorder } from "@/components/useReorder";
import { api } from "@/lib/api";
import { blankRecipient, check, isBoth, needsMobile, phoneVia, type Draft, type Phones, type Recipient, type SignMode } from "./draft";
import { Pick, type Option } from "./Pick";

type Colleague = { id: string; full_name: string };

const MODES: Option<SignMode>[] = [
  { value: "approval", label: "Lu et approuvé", hint: "Il peut lire le document, puis il signe « Lu et approuvé »." },
  { value: "read_required", label: "Lecture obligatoire", hint: "Il doit faire défiler toutes les pages avant de pouvoir signer." },
  { value: "receipt", label: "Accusé de réception", hint: "Il signe pour dire « j'ai reçu ». Il peut lire le document ensuite." },
];
const VIA = { sms: "SMS", whatsapp: "WhatsApp" } as const;
const PAID = "inclus dans Business et Entreprise";

/** The identity choices offered: simpler when everyone is reached both ways, since both are then always checked. */
function proofs(d: Draft, phones: Phones): Option<Draft["verify"]>[] {
  const signers = d.signers.filter((s) => s.role === "signer"), allBoth = signers.length > 0 && signers.every(isBoth);
  const ways = (["whatsapp", "sms"] as const).filter((v) => phones[v] !== "off");
  const none: Option<Draft["verify"]> = { value: "none", label: "Aucune", hint: "Le lien reçu suffit pour ouvrir le document. À garder pour les documents courants." };
  const anyReady = ways.some((v) => phones[v] === "ready");
  if (allBoth) return [
    ...(anyReady ? [] : [{ value: "email" as const, label: "Email et téléphone", hint: "Il tape le code reçu par email, et confirme son numéro de téléphone." }]),
    ...ways.map((v) => ({ value: v, label: `Email et ${VIA[v]}`, off: phones[v] === "plan" ? PAID : undefined,
      hint: `Il reçoit deux codes, un par email et un par ${VIA[v]}, et tape les deux.` })), none];
  return [
    { value: "email", label: "Code par email", hint: signers.some((s) => s.channel === "link")
      ? "Un code envoyé par email. Celui qui reçoit seulement le lien WhatsApp confirme son numéro." : "Il tape le code reçu par email avant d'ouvrir le document." },
    ...ways.map((v) => ({ value: v, label: `Code par ${VIA[v]}`, off: phones[v] === "plan" ? PAID : undefined,
      hint: `Il tape le code reçu par ${VIA[v]} sur son mobile avant d'ouvrir le document.` })), none];
}

export function StepSigners({ phones = { sms: "off", whatsapp: "off" }, initial, onChange, onBack, onNext }:
  { phones?: Phones; initial: Draft; onChange?: (d: Draft) => void; onBack: () => void; onNext: (d: Draft) => void }) {
  const [draft, setD] = useState(initial);
  const d = { ...draft, phone_via: phoneVia(draft, phones) };
  const [error, setError] = useState<ReturnType<typeof check>>(null);
  const [colleagues, setColleagues] = useState<Colleague[]>([]);
  const [said, setSaid] = useState("");
  const [added, setAdded] = useState<string | null>(null);
  useEffect(() => { api<Colleague[]>("/api/colleagues").then(setColleagues, () => undefined); }, []);
  useEffect(() => { onChange?.(draft); }, [draft]); // eslint-disable-line react-hooks/exhaustive-deps -- kept when the user goes back

  const move = (from: number, to: number) => {
    setSaid(`${d.signers[from].full_name || "Le destinataire"} est maintenant en position ${to + 1}`);
    setD((cur) => ({ ...cur, signers: moved(cur.signers, from, to) }));
  };
  const { box, start, dragging } = useReorder<HTMLOListElement>(move);
  const set = (key: string, patch: Partial<Recipient>) => {
    if (error?.key === key) setError(null);
    setD((cur) => ({ ...cur, signers: cur.signers.map((s) => (s.key === key ? { ...s, ...patch } : s)) }));
  };
  const add = (role: Recipient["role"]) => {
    const r = blankRecipient(role);
    setAdded(r.key);
    setD((cur) => ({ ...cur, signers: [...cur.signers, r] }));
  };

  function next() {
    const clean = { ...d, signers: d.signers.map((s) => ({ ...s, full_name: s.full_name.trim(), email: s.email.trim(), phone: s.phone.trim() })) };
    const err = check(clean);
    setError(err);
    if (!err) return onNext(clean);
    const row = [...(box.current?.children ?? [])].find((el) => (el as HTMLElement).dataset.key === err.key);
    row?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }

  const many = d.signers.length > 1, signers = d.signers.filter((s) => s.role === "signer");
  const options = proofs(d, phones);
  // everyone both ways: the choice shown is the way their phone is reached
  const proof = options.some((o) => o.value === d.verify) ? d.verify : d.phone_via ?? options[0].value;
  const bothNames = signers.filter(isBoth).map((s) => s.full_name.trim() || "un signataire");
  const phoneCheck = d.phone_via ? `un code par ${VIA[d.phone_via]}` : "leur numéro à confirmer";

  return (
    <div className="stack wiz">
      <div className="qhead">
        <div><h2>Qui doit le recevoir&nbsp;?</h2><p className="muted">Ajoutez chaque personne, et choisissez si elle signe ou reçoit seulement une copie.</p></div>
        {signers.length > 1 && (
          <label className="switch"><input type="checkbox" role="switch" checked={d.sequential} onChange={(e) => setD({ ...draft, sequential: e.target.checked })} />
            <span><b>Signer chacun son tour</b><span className="hint">{d.sequential ? "Dans l'ordre de la liste." : "Tous le reçoivent en même temps."}</span></span></label>
        )}
      </div>
      <ol className="people" ref={box}>
        {d.signers.map((s, i) => {
          const signs = s.role === "signer", linkOnly = signs && s.channel === "link", id = `p-${s.key}`;
          const who = s.full_name.trim() || `le destinataire ${i + 1}`;
          const toggle = (way: "email" | "link") => // the last one stays on: a signer is always reached somehow
            set(s.key, { channel: s.channel === "both" ? (way === "email" ? "link" : "email") : s.channel === way ? s.channel : "both" });
          return (
            <li key={s.key} data-key={s.key} role="group" aria-label={`Destinataire ${i + 1}`}
              className={["person", dragging === s.key && "held", error?.key === s.key && "wrong"].filter(Boolean).join(" ")}>
              {many && <span className="grip" title="Glisser pour déplacer" aria-hidden="true" onPointerDown={(e) => start(e, s.key)}><Icon name="grip" /></span>}
              <span className="num">{signs ? d.sequential && signers.length > 1 ? signers.indexOf(s) + 1 : <Icon name="pen" size={14} /> : <Icon name="mail" size={14} />}</span>
              <div className="cells">
                <div className="field nm"><label htmlFor={`${id}-n`}>Nom</label>
                  <input className="input" id={`${id}-n`} value={s.full_name} maxLength={200} placeholder="Nom et prénom" autoFocus={added === s.key}
                    onChange={(e) => set(s.key, { full_name: e.target.value })} /></div>
                <div className="field"><label htmlFor={`${id}-e`}>Email{linkOnly && " (facultatif)"}</label>
                  <input className="input" id={`${id}-e`} type="email" value={s.email} maxLength={254} placeholder="nom@entreprise.ci"
                    onChange={(e) => set(s.key, { email: e.target.value })} /></div>
                {signs ? (
                  <div className="field"><label htmlFor={`${id}-t`}>{s.channel !== "email" ? "Numéro WhatsApp" : needsMobile(s, d) ? "Mobile, pour le code" : "Téléphone (facultatif)"}</label>
                    <input className="input" id={`${id}-t`} type="tel" value={s.phone} maxLength={40} placeholder="07 00 00 00 00"
                      onChange={(e) => set(s.key, { phone: e.target.value })} /></div>
                ) : <p className="hint cc">Prévenu par email, il recevra aussi la version signée.</p>}
                <fieldset className="choices role"><legend className="sr">Rôle</legend>
                  {([["signer", "Signe"], ["cc", "Reçoit une copie"]] as const).map(([v, l]) => (
                    <label key={v} className="choice"><input type="radio" className="sr" name={`${id}-r`} checked={s.role === v} onChange={() => set(s.key, { role: v })} />{l}</label>
                  ))}
                </fieldset>
                {signs && (
                  <fieldset className="choices via"><legend className="sr">Envoi</legend>
                      {([["email", "Par email", "mail"], ["link", "Par WhatsApp", "chat"]] as const).map(([v, l, icon]) => {
                        const on = s.channel === v || s.channel === "both";
                        return <label key={v} className="choice"><input type="checkbox" className="sr" checked={on} onChange={() => toggle(v)} /><Icon name={on ? "check" : icon} size={15} />{l}</label>;
                      })}
                    <span className="hint">{s.channel === "both" ? "Les deux à la fois." : "Vous pouvez choisir les deux."}</span>
                  </fieldset>
                )}
              </div>
              <div className="acts">
                {many && <>
                  <button type="button" className="btn quiet" aria-label={`Monter ${who}`} disabled={i === 0} onClick={() => move(i, i - 1)}><Icon name="chevron" size={16} /></button>
                  <button type="button" className="btn quiet dn" aria-label={`Descendre ${who}`} disabled={i === d.signers.length - 1} onClick={() => move(i, i + 1)}><Icon name="chevron" size={16} /></button>
                  <button type="button" className="btn quiet" aria-label={`Retirer ${who}`}
                    onClick={() => setD((cur) => ({ ...cur, signers: cur.signers.filter((x) => x.key !== s.key) }))}><Icon name="x" size={16} /></button>
                </>}
              </div>
            </li>
          );
        })}
      </ol>
      <p className="sr" role="status">{said}</p>
      <div className="row">
        <button type="button" className="btn ghost" disabled={d.signers.length >= 50} onClick={() => add("signer")}><Icon name="plus" size={16} /> Ajouter un signataire</button>
        <button type="button" className="btn quiet" disabled={d.signers.length >= 50} onClick={() => add("cc")}><Icon name="plus" size={16} /> Ajouter une copie</button>
      </div>
      <div className="panel sets">
        <Pick title="Ce qu'il signe" name="mode" value={d.mode} options={MODES} onChange={(mode) => setD({ ...draft, mode })} />
        <Pick title="Vérifier son identité" name="proof" value={proof} options={options} onChange={(verify) => setD({ ...draft, verify })}
          note={d.verify !== "none" && bothNames.length > 0 && bothNames.length < signers.length
            && `Par email et WhatsApp à la fois (${bothNames.join(", ")}) : les deux sont vérifiés, un code par email et ${phoneCheck}.`} />
        {colleagues.length > 0 && (
          <fieldset className="set"><legend>Collègues en suivi</legend>
            <div className="chips">
              {colleagues.map((c) => {
                const on = d.watchers.includes(c.id);
                return (
                  <label key={c.id} className="chip">
                    <input type="checkbox" checked={on}
                      onChange={() => setD({ ...draft, watchers: on ? d.watchers.filter((w) => w !== c.id) : [...d.watchers, c.id] })} />
                    {c.full_name}
                  </label>
                );
              })}
            </div>
            <p className="hint">Facultatif. Ils voient l&apos;avancement et reçoivent un email à chaque signature, sans rien pouvoir modifier.</p>
          </fieldset>
        )}
      </div>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack}>Retour</button>
        <ErrorText>{error?.text}</ErrorText>
        <button type="button" className="btn" onClick={next}>Continuer</button>
      </div>
    </div>
  );
}
