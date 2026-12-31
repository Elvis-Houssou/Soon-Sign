"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText } from "@/components/ui";
import { api, ApiError, messageOf } from "@/lib/api";
import { prepareImage } from "@/lib/scan";
import type { CreatedDoc } from "@/lib/types";

type Item = { file: File; camera: boolean; url: string | null };

const isImage = (f: File) => f.type === "image/jpeg" || f.type === "image/png" || f.type.startsWith("image/");

const size = (n: number) => (n < 1e6 ? `${Math.max(1, Math.round(n / 1e3))} Ko` : `${(n / 1e6).toFixed(1).replace(".", ",")} Mo`);

/** Step 1: phone camera (native, plan R3) or file import, then upload as a draft. */
export function StepSource({ onCreated }: { onCreated: (doc: CreatedDoc) => void }) {
  const [title, setTitle] = useState("");
  const [bw, setBw] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  const urls = useRef<string[]>([]);
  useEffect(() => () => urls.current.forEach((u) => URL.revokeObjectURL(u)), []);

  function add(list: FileList | null, camera: boolean) {
    if (!list?.length) return;
    const added = [...list].map((file) => ({ file, camera, url: isImage(file) ? URL.createObjectURL(file) : null }));
    urls.current.push(...added.flatMap((a) => (a.url ? [a.url] : [])));
    // A PDF or Word file replaces what was there: the backend takes one document or a set of images.
    const file = added.find((a) => !a.url);
    setItems((cur) => (file ? [file] : [...cur.filter((c) => c.url), ...added]));
    // "Contrat_bail 2027.pdf" is already a fair title; a photo's name never is
    if (file) setTitle((t) => t || file.file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim());
    setError(null);
  }

  async function submit() {
    if (pending) return;
    if (!title.trim()) return setError("Donnez un titre au document.");
    if (!items.length) return setError("Prenez une photo ou importez un fichier.");
    setPending(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.set("title", title.trim());
      for (const [i, it] of items.entries()) {
        if (!it.url) fd.append("files", it.file, it.file.name);
        else {
          const img = await prepareImage(it.file, { bw: it.camera && bw }).catch(() => {
            throw new ApiError(0, `La photo ${i + 1} n'a pas pu être lue (format non pris en charge). Prenez-la à nouveau ou importez un JPG ou un PNG.`);
          });
          fd.append("files", img, `page-${i + 1}.jpg`);
        }
      }
      onCreated(await api<CreatedDoc>("/api/documents", { method: "POST", body: fd }));
    } catch (e) {
      setError(messageOf(e));
      setPending(false);
    }
  }

  const images = items.filter((i) => i.url), file = items.find((i) => !i.url);
  const pick = (
    <label className={items.length ? "btn ghost" : "btn"}>
      {file ? "Changer de fichier" : images.length ? "Ajouter des images" : "Choisir un fichier"}
      <input className="sr" type="file" accept=".pdf,.docx,image/jpeg,image/png" multiple aria-label="Importer un fichier"
        onChange={(e) => { add(e.target.files, false); e.target.value = ""; }} />
    </label>
  );
  const camera = (
    <label className="btn ghost">
      <Icon name="cam" />{images.length ? "Prendre une autre page" : "Prendre en photo"}
      <input className="sr" type="file" accept="image/*" capture="environment" multiple aria-label="Prendre en photo"
        onChange={(e) => { add(e.target.files, true); e.target.value = ""; }} />
    </label>
  );
  return (
    <div className="stack wiz">
      <div className="qhead"><div><h2>Quel document faire signer&nbsp;?</h2><p className="muted">Un fichier de votre ordinateur, ou une photo prise avec votre téléphone.</p></div></div>
      <div className={["drop", over && "over", items.length && "has"].filter(Boolean).join(" ")}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false); }}
        onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files, false); }}>
        {file ? (
          <div className="file" aria-live="polite"><Icon name="doc" size={28} /><b>{file.file.name}</b><span className="muted small">{size(file.file.size)}</span></div>
        ) : images.length > 0 ? (
          <div className="shots" aria-live="polite">
            <b className="small">{images.length} {images.length > 1 ? "pages" : "page"}</b>
            {images.map((it, i) => (
              <figure key={it.url} className="shot">
                {/* eslint-disable-next-line @next/next/no-img-element -- local preview of a photo */}
                <img src={it.url!} alt={`Page ${i + 1}`} style={{ filter: it.camera && bw ? "grayscale(1)" : undefined }} />
                <button type="button" className="btn quiet" aria-label={`Retirer la page ${i + 1}`}
                  onClick={() => setItems((cur) => cur.filter((c) => c !== it))}><Icon name="x" size={14} /></button>
              </figure>
            ))}
          </div>
        ) : (
          <><Icon name="up" size={34} /><p className="lead">Glissez votre document ici</p><p className="hint">PDF, Word, JPG ou PNG. En photo : une par page, à plat et bien éclairée.</p></>
        )}
        <div className="row">{pick}{!file && camera}</div>
        {images.some((i) => i.camera) && (
          <label className="toggle"><input type="checkbox" checked={bw} onChange={(e) => setBw(e.target.checked)} /> Noir et blanc</label>
        )}
      </div>
      <div className="field">
        <label htmlFor="title">Titre du document</label>
        <input className="input" id="title" value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} placeholder="Contrat de prestation 2027" />
        <span className="hint">C&apos;est le nom que verront les signataires.</span>
      </div>
      <div className="nav-btns">
        <ErrorText>{error}</ErrorText>
        <button type="button" className="btn" onClick={submit} disabled={pending} aria-busy={pending || undefined}>
          {pending ? "Envoi du fichier…" : "Continuer"}
        </button>
      </div>
    </div>
  );
}
