"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { ErrorText } from "@/components/ui";
import { api, ApiError, messageOf } from "@/lib/api";
import { prepareImage } from "@/lib/scan";
import type { CreatedDoc } from "@/lib/types";

type Item = { file: File; camera: boolean; url: string | null };

const isImage = (f: File) => f.type === "image/jpeg" || f.type === "image/png" || f.type.startsWith("image/");

/** Step 1: phone camera (native, plan R3) or file import, then upload as a draft. */
export function StepSource({ onCreated }: { onCreated: (doc: CreatedDoc) => void }) {
  const [title, setTitle] = useState("");
  const [bw, setBw] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const urls = useRef<string[]>([]);
  useEffect(() => () => urls.current.forEach((u) => URL.revokeObjectURL(u)), []);

  function add(list: FileList | null, camera: boolean) {
    if (!list?.length) return;
    const added = [...list].map((file) => ({ file, camera, url: isImage(file) ? URL.createObjectURL(file) : null }));
    urls.current.push(...added.flatMap((a) => (a.url ? [a.url] : [])));
    // A PDF or Word file replaces what was there: the backend takes one document or a set of images.
    setItems((cur) => (added.some((a) => !a.url) ? added.slice(0, 1) : [...cur.filter((c) => c.url), ...added]));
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

  const images = items.filter((i) => i.url);
  return (
    <div className="stack">
      <div className="field" style={{ maxWidth: 520 }}>
        <label htmlFor="title">Titre du document</label>
        <input className="input" id="title" value={title} maxLength={300} onChange={(e) => setTitle(e.target.value)} placeholder="Contrat de prestation 2027" />
      </div>
      <div className="choose">
        <div className="drop">
          <Icon name="cam" size={34} />
          <h2>Scanner avec le téléphone</h2>
          <p className="hint">Une photo par page, à plat et bien éclairée.</p>
          <label className="btn">
            Prendre en photo
            <input className="sr" type="file" accept="image/*" capture="environment" multiple aria-label="Prendre en photo"
              onChange={(e) => { add(e.target.files, true); e.target.value = ""; }} />
          </label>
          <label className="toggle"><input type="checkbox" checked={bw} onChange={(e) => setBw(e.target.checked)} /> Noir et blanc</label>
        </div>
        <div className="drop">
          <Icon name="up" size={34} />
          <h2>Importer un fichier</h2>
          <p className="hint">PDF, Word, JPG ou PNG.</p>
          <label className="btn ghost">
            Choisir un fichier
            <input className="sr" type="file" accept=".pdf,.docx,image/jpeg,image/png" multiple aria-label="Importer un fichier"
              onChange={(e) => { add(e.target.files, false); e.target.value = ""; }} />
          </label>
        </div>
      </div>
      {items.length > 0 && (
        <div className="shots" aria-live="polite">
          {items[0].url ? (
            <>
              <b className="small">{images.length} {images.length > 1 ? "pages" : "page"}</b>
              {images.map((it, i) => (
                <figure key={it.url} className="shot">
                  {/* eslint-disable-next-line @next/next/no-img-element -- local preview of a photo */}
                  <img src={it.url!} alt={`Page ${i + 1}`} style={{ filter: it.camera && bw ? "grayscale(1)" : undefined }} />
                  <button type="button" className="btn quiet" aria-label={`Retirer la page ${i + 1}`}
                    onClick={() => setItems((cur) => cur.filter((c) => c !== it))}><Icon name="x" size={14} /></button>
                </figure>
              ))}
            </>
          ) : (
            <p className="small"><Icon name="doc" size={16} /> {items[0].file.name}</p>
          )}
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <div className="nav-btns">
        <span />
        <button type="button" className="btn" onClick={submit} disabled={pending} aria-busy={pending || undefined}>
          {pending ? "Envoi du fichier…" : "Continuer"}
        </button>
      </div>
    </div>
  );
}
