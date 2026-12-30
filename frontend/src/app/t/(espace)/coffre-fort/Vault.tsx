"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { DocumentTable, type DocQuery } from "@/components/DocumentTable";
import { Icon } from "@/components/Icon";
import { Dialog, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { DocItem, Folder } from "@/lib/types";
import { buildTree, flatten, FolderTree, pathOf, type Selection } from "./FolderTree";
import { MoveDialog, type Movable } from "./MoveDialog";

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
  const [moving, setMoving] = useState<Movable | null>(null);
  const [refresh, setRefresh] = useState(0);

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

  async function restore(id: string) {
    try {
      await api(`/api/documents/${id}/restore`, { method: "POST" });
      toast("Document restauré");
      setRefresh((n) => n + 1);
      load();
    } catch (e) {
      toast(messageOf(e));
    }
  }

  const rowAction = (d: DocItem) => d.watching ? null : sel.kind === "trash"
    ? <button type="button" className="btn ghost small" onClick={() => restore(d.id)}>Restaurer</button>
    : <button type="button" className="btn ghost small icon-btn" title="Classer dans un dossier" onClick={() => setMoving(d)}>
      <Icon name="folder" size={16} /><span className="sr">Classer</span></button>;

  const path = sel.kind === "folder" ? pathOf(folders, sel.id) : [];
  const subfolders = sel.kind === "trash" || q ? [] : folders.filter((f) => f.parent_id === (sel.kind === "folder" ? sel.id : null))
    .sort((a, b) => a.name.localeCompare(b.name, "fr"));
  const pickValue = sel.kind === "folder" ? sel.id : sel.kind;
  return (
    <>
      <div className="top">
        <div><h1>Coffre-fort</h1><p className="muted">Chaque document est conservé avec toutes ses versions et sa preuve.</p></div>
        <div className="row">
          {sel.kind !== "trash" && (
            <button type="button" className="btn ghost" onClick={() => setEdit({ mode: "create", name: "" })}><Icon name="plus" size={16} />{folder ? "Nouveau sous-dossier" : "Nouveau dossier"}</button>
          )}
        </div>
      </div>
      <div className="vault">
        <FolderTree folders={folders} selected={sel} onSelect={select} />
        <section className="files">
          <label className="sr" htmlFor="folder-pick">Dossier affiché</label>
          <select id="folder-pick" className="input folder-pick" value={pickValue}
            onChange={(e) => select(e.target.value === "all" ? { kind: "all" } : e.target.value === "trash" ? { kind: "trash" } : { kind: "folder", id: e.target.value })}>
            <option value="all">Tous les documents</option>
            {flatten(buildTree(folders)).map(({ node, depth }) => (
              <option key={node.id} value={node.id}>{"\u00a0\u00a0".repeat(depth) + (depth ? "└ " : "") + node.name}{node.count ? ` (${node.count})` : ""}</option>
            ))}
            <option value="trash">Corbeille</option>
          </select>
          <div className="search">
            <Icon name="search" size={18} />
            <label className="sr" htmlFor="q">Rechercher</label>
            <input className="input" id="q" type="search" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Rechercher par titre, référence ou signataire…" />
          </div>
          <div className="files-head">
            <nav className="crumbs" aria-label="Emplacement">
              {sel.kind === "trash" ? <b>Corbeille</b> : <>
                {path.length ? <button type="button" onClick={() => select({ kind: "all" })}>Tous les documents</button> : <b>Tous les documents</b>}
                {path.map((f, i) => (
                  <span key={f.id}>
                    <span className="sep" aria-hidden="true">›</span>
                    {i === path.length - 1 ? <b aria-current="page">{f.name}</b> : <button type="button" onClick={() => select({ kind: "folder", id: f.id })}>{f.name}</button>}
                  </span>
                ))}
              </>}
            </nav>
            {folder && (
              <div className="row folder-acts">
                <button type="button" className="btn quiet small" onClick={() => setEdit({ mode: "rename", name: folder.name })}>Renommer</button>
                <a className="btn quiet small" href={`/api/folders/${folder.id}/export`} download>Exporter</a>
                <button type="button" className="btn quiet small" onClick={() => setEdit({ mode: "delete" })}>Supprimer</button>
              </div>
            )}
          </div>
          {sel.kind === "trash" && <p className="hint" style={{ marginBottom: 10 }}>Les documents restent 30 jours dans la corbeille, puis sont supprimés.</p>}
          {subfolders.length > 0 && (
            <ul className="folder-tiles" aria-label="Sous-dossiers">
              {subfolders.map((f) => (
                <li key={f.id}>
                  <button type="button" onClick={() => select({ kind: "folder", id: f.id })}>
                    <Icon name="folder" size={22} />
                    <span className="nm">{f.name}</span>
                    <span className="muted small">{f.count ? `${f.count} document${f.count > 1 ? "s" : ""}` : "Vide"}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <DocumentTable query={query} rowAction={rowAction} refresh={refresh}
            empty={<div className="empty"><p className="muted">{q ? "Aucun document ne correspond à cette recherche." : sel.kind === "trash" ? "La corbeille est vide." : folder ? "Ce dossier ne contient aucun document. Classez-y un document depuis la liste « Tous les documents »." : "Aucun document pour l'instant."}</p></div>} />
        </section>
      </div>

      <MoveDialog key={moving?.id ?? "closed"} doc={moving} onClose={() => setMoving(null)}
        onMoved={() => { setMoving(null); setRefresh((n) => n + 1); load(); }} />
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
