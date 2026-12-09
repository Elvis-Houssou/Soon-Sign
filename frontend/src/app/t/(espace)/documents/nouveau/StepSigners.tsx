"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText } from "@/components/ui";
import { blankRecipient, EMAIL_RE, type Draft, type Recipient } from "./draft";

/** Same checks as the backend's _check_send, so most mistakes are caught before the request. */
function check(signers: Recipient[]): string | null {
  if (!signers.some((s) => s.role === "signer")) return "Ajoutez au moins un signataire.";
  for (const s of signers) {
    if (!s.full_name.trim()) return "Le nom de chaque destinataire est obligatoire.";
    if (!EMAIL_RE.test(s.email.trim())) return `Adresse email invalide : ${s.email.trim() || "(vide)"}`;
  }
  if (new Set(signers.map((s) => s.email.trim().toLowerCase())).size !== signers.length)
    return "Chaque destinataire doit avoir une adresse email différente.";
  return null;
}

function Seg<T extends string | boolean>({ value, options, onChange }: { value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {options.map(([v, label]) => (
        <button key={label} type="button" aria-pressed={value === v} onClick={() => onChange(v)}>{label}</button>
      ))}
    </div>
  );
}

export function StepSigners({ initial, onBack, onNext }: { initial: Draft; onBack: () => void; onNext: (d: Draft) => void }) {
  const [d, setD] = useState(initial);
  const [error, setError] = useState<string | null>(null);

  const setSigner = (i: number, patch: Partial<Recipient>) =>
    setD((cur) => ({ ...cur, signers: cur.signers.map((s, k) => (k === i ? { ...s, ...patch } : s)) }));
  const move = (i: number) => setD((cur) => {
    const s = [...cur.signers];
    [s[i - 1], s[i]] = [s[i], s[i - 1]];
    return { ...cur, signers: s };
  });

  function next() {
    const err = check(d.signers);
    if (err) return setError(err);
    onNext({ ...d, signers: d.signers.map((s) => ({ ...s, full_name: s.full_name.trim(), email: s.email.trim(), phone: s.phone.trim() })) });
  }

  return (
    <div className="stack">
      <div className="panel">
        {d.signers.map((s, i) => (
          <div key={s.key} className="signer" role="group" aria-label={`Destinataire ${i + 1}`}>
            <span className="num">{i + 1}</span>
            <input className="input wide" aria-label="Nom" value={s.full_name} maxLength={200} placeholder="Nom et prénom"
              onChange={(e) => setSigner(i, { full_name: e.target.value })} />
            <input className="input wide" aria-label="Email" type="email" value={s.email} maxLength={254} placeholder="nom@entreprise.ci"
              onChange={(e) => setSigner(i, { email: e.target.value })} />
            <input className="input wide" aria-label="Téléphone (facultatif)" type="tel" value={s.phone} maxLength={40} placeholder="+225 …"
              onChange={(e) => setSigner(i, { phone: e.target.value })} />
            <select className="input wide" aria-label="Rôle" value={s.role} onChange={(e) => setSigner(i, { role: e.target.value as Recipient["role"] })}>
              <option value="signer">Signe</option>
              <option value="cc">Reçoit une copie</option>
            </select>
            <div className="row" style={{ gap: 0 }}>
              {d.sequential && i > 0 && (
                <button type="button" className="btn quiet" aria-label={`Monter ${s.full_name || `le destinataire ${i + 1}`}`} onClick={() => move(i)}>↑</button>
              )}
              <button type="button" className="btn quiet" aria-label="Retirer" disabled={d.signers.length === 1}
                onClick={() => setD((cur) => ({ ...cur, signers: cur.signers.filter((_, k) => k !== i) }))}><Icon name="x" size={16} /></button>
            </div>
          </div>
        ))}
        <div style={{ padding: "12px 16px" }}>
          <button type="button" className="btn quiet" disabled={d.signers.length >= 50}
            onClick={() => setD((cur) => ({ ...cur, signers: [...cur.signers, blankRecipient()] }))}>
            <Icon name="plus" size={16} /> Ajouter un signataire
          </button>
        </div>
      </div>
      <div className="opts">
        <div className="panel opt">
          <h3>Ordre de signature</h3>
          <p className="hint">{d.sequential ? "Chacun reçoit le document après la signature du précédent." : "Tout le monde reçoit le document en même temps."}</p>
          <Seg value={d.sequential} options={[[true, "Dans l'ordre"], [false, "Tous en même temps"]]} onChange={(sequential) => setD({ ...d, sequential })} />
        </div>
        <div className="panel opt">
          <h3>Niveau de signature</h3>
          <p className="hint">{d.signature_level === "advanced"
            ? "Code envoyé par email au signataire, qu'il saisit avant de signer. Recommandé pour les contrats."
            : "Le lien reçu par email suffit. Pour les documents internes et courants."}</p>
          <Seg value={d.signature_level} options={[["simple", "Simple"], ["advanced", "Avancée"]]} onChange={(signature_level) => setD({ ...d, signature_level })} />
        </div>
      </div>
      <ErrorText>{error}</ErrorText>
      <div className="nav-btns">
        <button type="button" className="btn ghost" onClick={onBack}>Retour</button>
        <button type="button" className="btn" onClick={next}>Continuer</button>
      </div>
    </div>
  );
}
