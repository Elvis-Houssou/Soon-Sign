"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DocumentTable, type DocQuery } from "@/components/DocumentTable";
import { CountUp } from "@/components/CountUp";
import { Icon } from "@/components/Icon";
import { useSlider } from "@/components/useSlider";
import { api } from "@/lib/api";
import type { Stats } from "@/lib/types";

export function minutes(m: number | null): string {
  if (m == null) return "—";
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60), r = m % 60;
  return r ? `${h} h ${String(r).padStart(2, "0")}` : `${h} h`;
}

const TABS: ({ label: string } & DocQuery)[] = [
  { label: "Tous" },
  { label: "En attente", status: "sent" },
  { label: "Ouverts, non signés", filter: "opened_unsigned" },
  { label: "Terminés", status: "completed" },
  { label: "Brouillons", status: "draft" },
  { label: "Je suis en suivi", filter: "watching" },
];

export function Dashboard({ firstName }: { firstName: string }) {
  const tabs = useSlider<HTMLDivElement>('[aria-selected="true"]');
  const [stats, setStats] = useState<Stats | null>(null);
  const [tab, setTab] = useState(0);
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => { api<Stats>("/api/documents/stats").then(setStats, () => undefined); }, []);
  useEffect(() => {
    const t = setTimeout(() => setQ(typed.trim()), 300);
    return () => clearTimeout(t);
  }, [typed]);

  return (
    <>
      <div className="top">
        <div><h1>Bonjour {firstName}</h1></div>
        <Link className="btn" href="/documents/nouveau"><Icon name="plus" />Nouveau document</Link>
      </div>
      {!stats ? <div className="stats wait" aria-hidden="true"><div /><div /><div /></div> : (
        <div className="stats">
          <button type="button" onClick={() => setTab(1)}><Icon name="mail" size={20} /><b><CountUp value={stats.pending} /></b><span>en attente de signature</span></button>
          <button type="button" onClick={() => setTab(3)}><Icon name="check" size={20} /><b><CountUp value={stats.completed_this_month} /></b><span>terminés ce mois-ci</span></button>
          <div><Icon name="clock" size={20} /><b>{stats.avg_sign_minutes == null ? minutes(null) : <CountUp value={stats.avg_sign_minutes} format={minutes} />}</b><span>de délai moyen de signature</span></div>
        </div>
      )}
      <section className="panel" aria-label="Documents">
        <div className="filters">
          <div role="tablist" ref={tabs}>
            {TABS.map((t, i) => (
              <button key={t.label} type="button" role="tab" aria-selected={tab === i} onClick={() => setTab(i)}>{t.label}</button>
            ))}
          </div>
          <label className="search">
            <span className="sr">Rechercher</span>
            <input className="input" type="search" placeholder="Titre, référence, signataire" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </label>
        </div>
        <DocumentTable query={{ status: TABS[tab].status, filter: TABS[tab].filter, q }} />
      </section>
    </>
  );
}
