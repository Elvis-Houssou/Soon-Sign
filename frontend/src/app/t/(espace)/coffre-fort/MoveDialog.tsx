"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { Dialog, ErrorText, toast } from "@/components/ui";
import { api, messageOf } from "@/lib/api";
import type { Folder } from "@/lib/types";
import { buildTree, flatten } from "./FolderTree";

export type Movable = { id: string; title: string; folder_id: string | null };

/** Picks the folder a document goes to; "no folder" keeps it at the root of the vault. Give it key={doc id} so each opening starts fresh. */
export function MoveDialog({ doc, onClose, onMoved }: { doc: Movable | null; onClose: () => void; onMoved: (folderId: string | null) => void }) {
  const [folders, setFolders] = useState<Folder[] | null>(null);
  const [target, setTarget] = useState<string | null>(doc?.folder_id ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!doc) return;
    api<Folder[]>("/api/folders").then(setFolders, (e) => setError(messageOf(e)));
  }, [doc]);

  async function move() {
    if (!doc || busy) return;
    setBusy(true);
    try {
      await api(`/api/documents/${doc.id}`, { method: "PATCH", json: { folder_id: target } });
      toast(target ? "Document classé" : "Document retiré du dossier");
      onMoved(target);
    } catch (e) {
      setError(messageOf(e));
    }
    setBusy(false);
  }

  const options = [{ id: null as string | null, name: "Aucun dossier", depth: 0 },
    ...flatten(buildTree(folders ?? [])).map(({ node, depth }) => ({ id: node.id as string | null, name: node.name, depth }))];
  return (
    <Dialog open={doc !== null} onClose={onClose} title="Classer le document">
      <p className="muted small">« {doc?.title} »</p>
      {!folders ? <p className="muted" aria-busy="true">Chargement…</p> : (
        <div className="pick" role="radiogroup" aria-label="Dossier">
          {options.map((o) => (
            <label key={o.id ?? "root"} className="pick-row" style={{ paddingLeft: 12 + o.depth * 18 }}>
              <input type="radio" name="move-to" checked={target === o.id} onChange={() => setTarget(o.id)} />
              <Icon name={o.id ? "folder" : "vault"} size={17} />
              <span>{o.name}</span>
              {o.id === doc?.folder_id && <span className="tag">Actuel</span>}
            </label>
          ))}
          {folders.length === 0 && <p className="hint">Créez vos dossiers depuis le coffre-fort pour y ranger vos documents.</p>}
        </div>
      )}
      <ErrorText>{error}</ErrorText>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button type="button" className="btn ghost" onClick={onClose}>Annuler</button>
        <button type="button" className="btn" disabled={busy || !folders || target === doc?.folder_id} onClick={move}>Classer ici</button>
      </div>
    </Dialog>
  );
}
