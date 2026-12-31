"use client";

import { useState } from "react";
import { Logo } from "@/components/Logo";

const EXAMPLES = [
  { short: "Les Métis", app_name: "Les Métis Sign", color: "#0F6B4F", mono: "LM", url: "lesmetis.soonsign.com" },
  { short: "Koné & Associés", app_name: "Koné & Associés Sign", color: "#8C1D3A", mono: "KA", url: "sign.cabinet-kone.ci" },
  { short: "Soon Sign", app_name: "Soon Sign", color: "#1B2FB3", mono: "S", url: "app.soonsign.com" },
];

export function WhiteLabel() {
  const [i, setI] = useState(0);
  const t = EXAMPLES[i];
  return (
    <div className="wl">
      <div>
        <p className="sub" style={{ marginTop: 0 }}>Vos clients et vos équipes voient votre logo, votre couleur et votre adresse. Pas la nôtre.</p>
        <div className="swatch" role="group" aria-label="Exemples d'entreprises">
          {EXAMPLES.map((e, k) => <button key={e.short} type="button" aria-pressed={k === i} onClick={() => setI(k)}>{e.short}</button>)}
        </div>
      </div>
      <div className="wl-demo" aria-label="Aperçu de la marque" style={{ "--brand": t.color } as React.CSSProperties}>
        <div className="name"><Logo tenant={{ ...t, logo_url: null }} size={52} /><span>{t.app_name}</span></div>
        <p className="url">{t.url}</p>
        <span className="btn">Ouvrir le document</span>
      </div>
    </div>
  );
}
