"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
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

/** onDraft receives what the preview should show, at every change. */
export function BrandForm({ tenant, onDraft }: { tenant: Brand; onDraft?: (b: Brand) => void }) {
  const router = useRouter();
  const [saved, setSaved] = useState(tenant);
  const [draft, setDraft] = useState(tenant);
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [pending, setPending] = useState(false);
  const [over, setOver] = useState(false);

  const valid = HEX.test(draft.color);
  const shown = valid ? draft.color.toUpperCase() : saved.color;
  const { app_name, mono, logo_url } = draft;
  useEffect(() => { onDraft?.({ app_name: app_name || " ", mono: mono || "?", color: shown, logo_url }); }, [app_name, mono, shown, logo_url]); // eslint-disable-line react-hooks/exhaustive-deps

  const changed = Object.fromEntries((["app_name", "mono", "color"] as const)
    .map((k) => [k, k === "color" ? draft.color.toUpperCase() : draft[k].trim()] as const).filter(([k, v]) => v !== saved[k]));
  const dirty = Object.keys(changed).length > 0;

  async function save() {
    if (pending || !dirty) return;
    const errs: typeof errors = {};
    if (app_name.trim().length < 2 || app_name.trim().length > 60) errs.app_name = "Le nom doit comporter de 2 à 60 caractères.";
    if (!/^[A-ZÀ-ÖØ-Þ]{1,3}$/.test(mono)) errs.mono = "1 à 3 lettres majuscules.";
    if (!valid) errs.color = "Format attendu : # suivi de 6 caractères (ex. #0F6B4F).";
    setErrors(errs);
    if (Object.keys(errs).length) return;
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

  return (
    <form className="stack brand-form" onSubmit={(e) => { e.preventDefault(); save(); }}>
      <div className="lead-in">
        <h2>L&apos;identité de votre espace</h2>
        <p className="muted">Ce que voient vos employés et les personnes à qui vous envoyez des documents.</p>
      </div>
      <div className="field">
        <label htmlFor="bname">Nom de la plateforme</label>
        <input className="input" id="bname" maxLength={60} value={app_name} onChange={(e) => setDraft({ ...draft, app_name: e.target.value })} />
        <p className="hint">Affiché dans l&apos;application et dans les emails. Exemple : « Les Métis Sign ».</p>
        <ErrorText>{errors.app_name ?? null}</ErrorText>
      </div>
      <div className="field">
        <span className="label">Logo</span>
        <div className={over ? "logo-up over" : "logo-up"} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files[0]); }}>
          <Logo key={logo_url} tenant={{ ...draft, color: shown, mono: mono || "?" }} size={72} />
          <div>
            <label className="btn ghost">{logo_url ? "Changer le logo" : "Choisir un fichier"}
              <input className="sr" type="file" accept=".png,.svg,image/png,image/svg+xml" aria-label="Importer un logo"
                onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
            </label>
            <p className="hint">Ou glissez-le ici. SVG ou PNG carré, 512 px minimum, 1 Mo maximum.</p>
          </div>
        </div>
        <ErrorText>{errors.logo ?? null}</ErrorText>
      </div>
      {!logo_url && (
        <div className="field">
          <label htmlFor="bmono">Initiales</label>
          <input className="input" id="bmono" maxLength={3} style={{ maxWidth: 120 }} value={mono} onChange={(e) => setDraft({ ...draft, mono: e.target.value.toUpperCase() })} />
          <p className="hint">Affichées tant que vous n&apos;avez pas de logo.</p>
          <ErrorText>{errors.mono ?? null}</ErrorText>
        </div>
      )}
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
        <p className="hint">Boutons, liens et en-têtes d&apos;emails. Le bleu de la mention « Lu et approuvé » et le vert « Signé » ne changent pas.</p>
        {valid && tooLight(draft.color) && <p className="warn">Cette couleur est trop claire : le texte blanc des boutons serait difficile à lire. Choisissez une teinte plus foncée.</p>}
        <ErrorText>{errors.color ?? null}</ErrorText>
      </div>
      <ErrorText>{errors.form ?? null}</ErrorText>
      {dirty && (
        <div className="savebar">
          <span>Modifications non enregistrées</span>
          <button type="button" className="btn ghost small" disabled={pending} onClick={() => { setDraft(saved); setErrors({}); }}>Annuler</button>
          <button type="submit" className="btn small" disabled={pending} aria-busy={pending || undefined}>Enregistrer la marque</button>
        </div>
      )}
    </form>
  );
}
