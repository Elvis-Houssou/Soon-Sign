"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { DocumentTable, type DocQuery } from "@/components/DocumentTable";
import { Icon } from "@/components/Icon";
import { Dialog, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { Folder } from "@/lib/types";
import { FolderTree, type Selection } from "./FolderTree";

type Edit = { mode: "create" | "rename"; name: string } | { mode: "delete" } | null;

const urlOf = (s: Selection) =>
  s.kind === "folder" ? `/coffre-fort?dossier=${s.id}` : s.kind === "trash" ? "/coffre-fort?vue=corbeille" : "/coffre-fort";

export function Vault({ dossier, vue }: { dossier: string | null; vue: string | null }) {
  const router = useRouter();
  const [folders, setFolders] = useState<Folder[]>([]);
  const [sel, setSel] = useState<Selection>(
    vue === "corbeille" ? { kind: "trash" } : dossier ? { kind: "folder", id: dossier } : { kind: "all" });
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<Edit>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api<Folder[]>("/api/folders").then(setFolders, (e) => toast(messageOf(e))), []);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const t = setTimeout(() => setQ(typed.trim()), 300);
    return () => clearTimeout(t);
  }, [typed]);

  function select(s: Selection) {
    setSel(s);
    router.replace(urlOf(s), { scroll: false });
  }

  const folder = sel.kind === "folder" ? folders.find((f) => f.id === sel.id) : undefined;
  const query: DocQuery = sel.kind === "trash" ? { status: "trash" } : sel.kind === "folder" ? { folder_id: sel.id } : {};
  if (q) query.q = q;

  async function save() {
    if (!edit || busy) return;
    setBusy(true);
    try {
      if (edit.mode === "create") {
        const parent_id = sel.kind === "folder" ? sel.id : null;
        await api("/api/folders", { method: "POST", json: { name: edit.name.trim(), parent_id } });
        toast("Dossier créé");
      } else if (edit.mode === "rename" && folder) {
        await api(`/api/folders/${folder.id}`, { method: "PATCH", json: { name: edit.name.trim() } });
        toast("Dossier renommé");
      } else if (edit.mode === "delete" && folder) {
        await api(`/api/folders/${folder.id}`, { method: "DELETE" });
        toast("Dossier supprimé");
        select(folder.parent_id ? { kind: "folder", id: folder.parent_id } : { kind: "all" });
      }
      setEdit(null);
      await load();
    } catch (e) {
      setEdit(null);
      toast(messageOf(e));
    }
    setBusy(false);
  }

  const title = sel.kind === "trash" ? "Corbeille" : folder?.name ?? (sel.kind === "folder" ? "Dossier" : "Tous les documents");
  return (
    <>
      <div className="top">
        <div><h1>Coffre-fort</h1><p className="muted">Chaque document est conservé avec toutes ses versions et sa preuve.</p></div>
        <div className="row">
          {sel.kind !== "trash" && (
            <button type="button" className="btn ghost" onClick={() => setEdit({ mode: "create", name: "" })}><Icon name="plus" size={16} />Nouveau dossier</button>
          )}
          {folder && (
            <a className="btn ghost" href={`/api/folders/${folder.id}/export`} download><Icon name="down" size={16} />Exporter le dossier</a>
          )}
        </div>
      </div>
      <div className="vault">
        <FolderTree folders={folders} selected={sel} onSelect={select} />
        <section className="files">
          <div className="search">
            <Icon name="search" size={18} />
            <label className="sr" htmlFor="q">Rechercher</label>
            <input className="input" id="q" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Rechercher par titre ou référence…" />
          </div>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <p className="crumbs"><b>{title}</b></p>
            {folder && (
              <div className="row" style={{ gap: 4 }}>
                <button type="button" className="btn quiet" onClick={() => setEdit({ mode: "rename", name: folder.name })}>Renommer</button>
                <button type="button" className="btn quiet" onClick={() => setEdit({ mode: "delete" })}>Supprimer</button>
              </div>
            )}
          </div>
          {sel.kind === "trash" && <p className="hint" style={{ marginBottom: 10 }}>Les documents restent 30 jours dans la corbeille.</p>}
          <DocumentTable query={query} empty={<p>{q ? "Aucun document ne correspond à cette recherche." : sel.kind === "trash" ? "La corbeille est vide." : "Aucun document ici pour l'instant."}</p>} />
        </section>
      </div>

      <Dialog open={edit !== null} onClose={() => setEdit(null)}
        title={edit?.mode === "create" ? "Nouveau dossier" : edit?.mode === "rename" ? "Renommer le dossier" : `Supprimer « ${folder?.name ?? ""} » ?`}>
        {edit && edit.mode !== "delete" ? (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); save(); }}>
            <div className="field">
              <label htmlFor="fname">Nom du dossier</label>
              <input className="input" id="fname" required maxLength={100} autoFocus value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
            </div>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="submit" className="btn" disabled={busy || !edit.name.trim()}>{edit.mode === "create" ? "Créer" : "Renommer"}</button>
            </div>
          </form>
        ) : (
          <div className="stack">
            <p>Seul un dossier vide peut être supprimé.</p>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button type="button" className="btn ghost" onClick={() => setEdit(null)}>Garder</button>
              <button type="button" className="btn danger" disabled={busy} onClick={save}>Supprimer</button>
            </div>
          </div>
        )}
      </Dialog>
    </>
  );
}
