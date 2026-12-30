"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { Brand } from "@/lib/types";

const PRESETS = ["#0F6B4F", "#1B2FB3", "#8C1D3A", "#C2410C", "#0E7490", "#6D28D9", "#171A26"];
const HEX = /^#[0-9A-Fa-f]{6}$/;

/** Same formula as the backend check_color: white text needs a 4.5 contrast ratio. */
function tooLight(hex: string): boolean {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 1.05 / (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] + 0.05) < 4.5;
}

type Field = "app_name" | "mono" | "color" | "logo" | "form";
const fieldOf = (msg: string): Field => (/couleur/i.test(msg) ? "color" : /monogramme|initiales/i.test(msg) ? "mono" : /nom/i.test(msg) ? "app_name" : "form");

export function BrandForm({ tenant }: { tenant: Brand }) {
  const router = useRouter();
  const [saved, setSaved] = useState(tenant);
  const [draft, setDraft] = useState(tenant);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [pending, setPending] = useState(false);

  const valid = HEX.test(draft.color);
  const shown = valid ? draft.color.toUpperCase() : saved.color;

  async function save() {
    if (pending) return;
    const changed = Object.fromEntries((["app_name", "mono", "color"] as const)
      .filter((k) => draft[k].trim() !== saved[k]).map((k) => [k, k === "color" ? draft.color.toUpperCase() : draft[k].trim()]));
    const errs: typeof errors = {};
    if (draft.app_name.trim().length < 2 || draft.app_name.trim().length > 60) errs.app_name = "Le nom doit comporter de 2 à 60 caractères.";
    if (!/^[A-ZÀ-ÖØ-Þ]{1,3}$/.test(draft.mono)) errs.mono = "1 à 3 lettres majuscules.";
    if (!valid) errs.color = "Format attendu : # suivi de 6 caractères (ex. #0F6B4F).";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    if (!Object.keys(changed).length) return toast("Aucune modification à enregistrer");
    setPending(true);
    try {
      const b = await api<Brand>("/api/branding", { method: "PATCH", json: changed });
      setSaved(b);
      setDraft(b);
      toast("Marque enregistrée");
      router.refresh();
    } catch (e) {
      const msg = messageOf(e);
      setErrors({ [fieldOf(msg)]: msg });
    }
    setPending(false);
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    setErrors({});
    const fd = new FormData();
    fd.set("file", file, file.name);
    try {
      const b = await api<Brand>("/api/branding/logo", { method: "POST", body: fd });
      setSaved((s) => ({ ...s, logo_url: b.logo_url }));
      setDraft((d) => ({ ...d, logo_url: b.logo_url }));
      toast("Logo mis à jour");
      router.refresh();
    } catch (e) {
      setErrors({ logo: messageOf(e) });
    }
  }

  const preview: Brand = { ...draft, color: shown, app_name: draft.app_name || " ", mono: draft.mono || "?" };
  return (
    <>
      <div className="top">
        <div><h1>Marque</h1><p className="muted">Ce que voient vos collaborateurs et les personnes à qui vous envoyez des documents.</p></div>
        <button type="button" className="btn brand-save" disabled={pending} aria-busy={pending || undefined} onClick={save}>Enregistrer la marque</button>
      </div>
      <div className="brand-grid">
        <form className="panel brand-form" onSubmit={(e) => { e.preventDefault(); save(); }}>
          <section>
            <div className="field">
              <label htmlFor="bname">Nom de la plateforme</label>
              <input className="input" id="bname" maxLength={60} value={draft.app_name} onChange={(e) => setDraft({ ...draft, app_name: e.target.value })} />
              <p className="hint">Affiché dans l&apos;application et dans les emails. Exemple : « Les Métis Sign ».</p>
              <ErrorText>{errors.app_name ?? null}</ErrorText>
            </div>
            <div className="field">
              <span className="label">Logo</span>
              <div className="logo-up">
                <Logo tenant={preview} size={64} />
                <div>
                  <label className="btn ghost">Importer un logo
                    <input className="sr" type="file" accept=".png,.svg,image/png,image/svg+xml" aria-label="Importer un logo"
                      onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
                  </label>
                  <p className="hint" style={{ marginTop: 6 }}>SVG ou PNG carré, 512 px minimum, 1 Mo maximum. Sans logo, nous affichons vos initiales.</p>
                </div>
              </div>
              <ErrorText>{errors.logo ?? null}</ErrorText>
            </div>
            <div className="field" style={{ maxWidth: 200 }}>
              <label htmlFor="bmono">Initiales</label>
              <input className="input" id="bmono" maxLength={3} value={draft.mono} onChange={(e) => setDraft({ ...draft, mono: e.target.value.toUpperCase() })} />
              <ErrorText>{errors.mono ?? null}</ErrorText>
            </div>
          </section>
          <section>
            <div className="field" role="group" aria-labelledby="bcolor-l">
              <span className="label" id="bcolor-l">Couleur principale</span>
              <div className="colors">
                {PRESETS.map((c) => (
                  <button key={c} type="button" style={{ background: c }} aria-label={`Couleur ${c}`}
                    aria-pressed={c === draft.color.toUpperCase()} onClick={() => setDraft({ ...draft, color: c })} />
                ))}
                <input type="color" aria-label="Choisir une autre couleur" value={shown.toLowerCase()} onChange={(e) => setDraft({ ...draft, color: e.target.value.toUpperCase() })} />
                <input className="input hex" aria-label="Code couleur" maxLength={7} value={draft.color} onChange={(e) => setDraft({ ...draft, color: e.target.value })} />
              </div>
              <p className="hint">Boutons, liens et en-têtes d&apos;emails. Le violet du cachet « Lu et approuvé » et le vert « Signé » ne changent pas.</p>
              {valid && tooLight(draft.color) && <p className="warn">Cette couleur est trop claire : le texte blanc des boutons serait difficile à lire. Choisissez une teinte plus foncée.</p>}
              <ErrorText>{errors.color ?? null}</ErrorText>
            </div>
          </section>
          <ErrorText>{errors.form ?? null}</ErrorText>
        </form>
        <div className="pv" aria-label="Aperçu en direct" style={{ "--brand": shown } as React.CSSProperties}>
          <h2>Aperçu</h2>
          <div className="phone">
            <div className="hd"><Logo tenant={preview} size={24} /><span>{preview.app_name}</span></div>
            <div className="bd">
              <div className="card">Aïcha Kouassi vous invite à signer<b>Contrat de prestation 2027</b></div>
            </div>
            <div className="act"><span className="btn ghost">Passer et signer</span><span className="btn">Page suivante</span></div>
          </div>
          <div className="mail">
            <div className="mt"><Logo tenant={preview} size={22} /><span>{preview.app_name}</span></div>
            <div className="mb"><b>Aïcha Kouassi vous invite à signer « Contrat de prestation 2027 »</b>
              <span className="btn" style={{ marginTop: 12, padding: "9px 14px" }}>Ouvrir le document</span></div>
          </div>
        </div>
      </div>
    </>
  );
}
