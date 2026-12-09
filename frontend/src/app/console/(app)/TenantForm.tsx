"use client";

import { useRef, useState } from "react";
import { ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";

/** Company name → subdomain: lowercase, no accents, single dashes, at most 30 characters (backend rule). */
export function slugify(name: string): string {
  return name.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 30).replace(/-+$/, "");
}

export const PLANS = { starter: "Starter", business: "Business", enterprise: "Entreprise" } as const;

export function TenantForm({ domain, onCreated }: { domain: string; onCreated: () => void }) {
  const [f, setF] = useState({ name: "", app_name: "", slug: "", color: "#0E7490", plan: "business", admin_email: "", admin_name: "", trial: true });
  const [slugEdited, setSlugEdited] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);

  async function submit() {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try {
      await api("/api/console/tenants", { method: "POST", json: {
        name: f.name.trim(), slug: f.slug, app_name: f.app_name.trim() || null, color: f.color.toUpperCase(), plan: f.plan,
        admin_email: f.admin_email.trim(), admin_name: f.admin_name.trim(), trial: f.trial } });
      toast(`Espace créé. Invitation envoyée à ${f.admin_email.trim()}.`);
      onCreated();
    } catch (e) {
      setError(messageOf(e));
    }
    busy.current = false;
    setPending(false);
  }

  return (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <div className="field"><label htmlFor="fn">Nom de l&apos;entreprise</label>
        <input className="input" id="fn" required maxLength={200} placeholder="Ex. : Assur'Lagune" value={f.name}
          onChange={(e) => setF({ ...f, name: e.target.value, slug: slugEdited ? f.slug : slugify(e.target.value) })} /></div>
      <div className="field"><label htmlFor="fa">Nom de la plateforme</label>
        <input className="input" id="fa" maxLength={200} placeholder={f.name ? `${f.name.trim()} Sign` : "Ex. : Assur'Lagune Sign"} value={f.app_name}
          onChange={(e) => setF({ ...f, app_name: e.target.value })} /></div>
      <div className="field"><label htmlFor="fs">Adresse</label>
        <div className="addr"><input id="fs" required minLength={3} maxLength={30} value={f.slug}
          onChange={(e) => { setSlugEdited(true); setF({ ...f, slug: e.target.value.toLowerCase() }); }} /><span>.{domain}</span></div>
        <p className="hint">3 à 30 caractères : minuscules, chiffres et tirets.</p></div>
      <div className="row2">
        <div className="field"><label htmlFor="fp">Plan</label>
          <select className="input" id="fp" value={f.plan} onChange={(e) => setF({ ...f, plan: e.target.value })}>
            {Object.entries(PLANS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></div>
        <div className="field"><label htmlFor="fc">Couleur</label>
          <input className="input" type="color" id="fc" value={f.color.toLowerCase()} style={{ height: 44, padding: 4 }} onChange={(e) => setF({ ...f, color: e.target.value })} /></div>
      </div>
      <div className="field"><label htmlFor="fe">Email de l&apos;administrateur</label>
        <input className="input" id="fe" type="email" required maxLength={254} placeholder="direction@entreprise.ci" value={f.admin_email}
          onChange={(e) => setF({ ...f, admin_email: e.target.value })} />
        <p className="hint">Il recevra une invitation pour créer son mot de passe.</p></div>
      <div className="field"><label htmlFor="fan">Nom de l&apos;administrateur</label>
        <input className="input" id="fan" required maxLength={200} value={f.admin_name} onChange={(e) => setF({ ...f, admin_name: e.target.value })} /></div>
      <label className="toggle"><input type="checkbox" checked={f.trial} onChange={(e) => setF({ ...f, trial: e.target.checked })} /> Période d&apos;essai de 30 jours</label>
      <ErrorText>{error}</ErrorText>
      <button className="btn lg" type="submit" disabled={pending} aria-busy={pending || undefined}>Créer l&apos;espace</button>
    </form>
  );
}
