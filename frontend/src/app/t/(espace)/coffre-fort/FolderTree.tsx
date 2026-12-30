"use client";

import { Icon } from "@/components/Icon";
import type { Folder } from "@/lib/types";

export type FolderNode = Folder & { children: FolderNode[] };
export type Selection = { kind: "all" } | { kind: "trash" } | { kind: "folder"; id: string };

export function buildTree(folders: Folder[]): FolderNode[] {
  const nodes = new Map(folders.map((f) => [f.id, { ...f, children: [] as FolderNode[] }]));
  const roots: FolderNode[] = [];
  for (const n of nodes.values()) (n.parent_id && nodes.get(n.parent_id)?.children || roots).push(n);
  const sort = (list: FolderNode[]) => {
    list.sort((a, b) => a.name.localeCompare(b.name, "fr"));
    list.forEach((n) => sort(n.children));
  };
  sort(roots);
  return roots;
}

/** Depth-first list for indented pickers (move window, mobile folder menu). */
export function flatten(nodes: FolderNode[], depth = 0): { node: FolderNode; depth: number }[] {
  return nodes.flatMap((node) => [{ node, depth }, ...flatten(node.children, depth + 1)]);
}

/** Root first: the breadcrumb of a folder. */
export function pathOf(folders: Folder[], id: string | null): Folder[] {
  const byId = new Map(folders.map((f) => [f.id, f]));
  const path: Folder[] = [];
  for (let f = id ? byId.get(id) : undefined; f && path.length < 50; f = f.parent_id ? byId.get(f.parent_id) : undefined) path.unshift(f);
  return path;
}

export function FolderTree({ folders, selected, onSelect }:
  { folders: Folder[]; selected: Selection; onSelect: (s: Selection) => void }) {
  const current = (s: Selection) => JSON.stringify(s) === JSON.stringify(selected) || undefined;
  const branch = (list: FolderNode[]) => (
    <ul>
      {list.map((n) => (
        <li key={n.id}>
          <button type="button" aria-current={current({ kind: "folder", id: n.id })} onClick={() => onSelect({ kind: "folder", id: n.id })}>
            <Icon name="folder" size={17} /><span className="nm">{n.name}</span>{n.count > 0 && <span className="count">{n.count}</span>}
          </button>
          {n.children.length > 0 && branch(n.children)}
        </li>
      ))}
    </ul>
  );
  return (
    <nav className="panel tree" aria-label="Dossiers">
      <ul>
        <li><button type="button" aria-current={current({ kind: "all" })} onClick={() => onSelect({ kind: "all" })}><Icon name="vault" size={17} />Tous les documents</button></li>
      </ul>
      {branch(buildTree(folders))}
      <ul className="trash">
        <li><button type="button" aria-current={current({ kind: "trash" })} onClick={() => onSelect({ kind: "trash" })}><Icon name="x" size={17} />Corbeille</button></li>
      </ul>
    </nav>
  );
}
