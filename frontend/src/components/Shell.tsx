"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import type { Brand, Me } from "@/lib/types";
import { Icon, type IconName } from "./Icon";
import { Logo } from "./Logo";
import { useSlider } from "./useSlider";

const ITEMS: { href: string; icon: IconName; label: string; short?: string; admin?: boolean }[] = [
  { href: "/", icon: "home", label: "Tableau de bord", short: "Accueil" },
  { href: "/coffre-fort", icon: "vault", label: "Coffre-fort" },
  { href: "/equipe", icon: "team", label: "Équipe", admin: true },
  { href: "/marque", icon: "brand", label: "Marque", admin: true },
];

export const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("");

/** Sidebar of maquettes/app.js renderSide. */
export function Shell({ me, tenant, children }: { me: Me; tenant: Brand; children: React.ReactNode }) {
  const path = usePathname();
  const nav = useSlider<HTMLElement>('[aria-current="page"]');
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/documents/") && !path.startsWith("/documents/nouveau") : path.startsWith(href));
  async function logout() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    location.assign("/connexion");
  }
  return (
    <div className="shell">
      <aside className="side">
        <div className="tenant"><span className="logo"><Logo tenant={tenant} /></span><span>{tenant.app_name}</span></div>
        <Link className="btn" href="/documents/nouveau"><Icon name="plus" /><span>Nouveau document</span></Link>
        <nav className="nav" aria-label="Menu principal" ref={nav}>
          {ITEMS.filter((i) => !i.admin || me.role === "admin").map((i) => (
            <Link key={i.href} href={i.href} aria-current={active(i.href) ? "page" : undefined}>
              <Icon name={i.icon} /><span className={i.short && "long"}>{i.label}</span>{i.short && <span className="short" aria-hidden="true">{i.short}</span>}
            </Link>
          ))}
        </nav>
        <div className="foot">
          <div className="user">
            <span className="avatar" aria-hidden="true">{initials(me.full_name)}</span>
            <div><b>{me.full_name}</b><div className="muted small">{me.role === "admin" ? "Administrateur·rice" : "Membre"}</div></div>
          </div>
          <button type="button" className="btn ghost" onClick={logout} title="Se déconnecter"><Icon name="out" size={16} /><span>Se déconnecter</span></button>
        </div>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
