"use client";

import { useState } from "react";
import { Icon, type IconName } from "@/components/Icon";
import { useSlider } from "@/components/useSlider";
import type { Brand, DomainState, OrgEmailState } from "@/lib/types";
import { BrandForm } from "./BrandForm";
import { CustomDomain } from "./CustomDomain";
import { OrgEmail } from "./OrgEmail";
import { Preview } from "./Preview";

type Tab = "identity" | "domain" | "email";

/** Three short subjects instead of one long page; the preview beside them always shows the result. */
export function BrandPage({ tenant }: { tenant: Brand }) {
  const [tab, setTab] = useState<Tab>("identity");
  const [brand, setBrand] = useState(tenant);
  const [domain, setDomain] = useState<DomainState | null>(null);
  const [mail, setMail] = useState<OrgEmailState | null>(null);
  const bar = useSlider<HTMLDivElement>('[aria-selected="true"]');

  const own = mail?.sending === "active";
  const sender = !mail ? "" : !own ? mail.platform_email : mail.staff ? `aicha@${mail.email!.split("@")[1]}` : mail.email!;
  const host = !domain ? "" : domain.status === "active" ? domain.domain! : domain.platform_host;
  const waiting = "En attente";
  const tabs: { id: Tab; icon: IconName; label: string; info: string }[] = [
    { id: "identity", icon: "brand", label: "Identité", info: "Nom, logo, couleur" },
    { id: "domain", icon: "globe", label: "Adresse", info: domain?.status === "pending" ? waiting : host },
    { id: "email", icon: "mail", label: "Emails", info: mail?.sending === "pending" ? waiting : own ? `@${mail!.email!.split("@")[1]}` : mail?.email ?? "Adresse de Soon Sign" },
  ];

  function onKey(e: React.KeyboardEvent) {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    const next = tabs[(tabs.findIndex((t) => t.id === tab) + step + tabs.length) % tabs.length].id;
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  return (
    <>
      <div className="top">
        <div><h1>Marque</h1><p className="muted">Votre espace aux couleurs de votre entreprise, jusqu&apos;à l&apos;adresse et aux emails.</p></div>
      </div>
      <div className="btabs" role="tablist" aria-label="Réglages de la marque" ref={bar} onKeyDown={onKey}>
        {tabs.map((t) => (
          <button key={t.id} id={`tab-${t.id}`} type="button" role="tab" aria-label={t.label} aria-selected={tab === t.id} aria-controls={`panel-${t.id}`}
            tabIndex={tab === t.id ? 0 : -1} onClick={() => setTab(t.id)}>
            <Icon name={t.icon} size={20} /><span><b>{t.label}</b><span className="info">{t.info || "\u00a0"}</span></span>
          </button>
        ))}
      </div>
      <div className="brand-grid">
        <div>
          {/* all three stay mounted: an unsaved change survives a look at another tab */}
          <div className="panel brand-panel" role="tabpanel" id="panel-identity" aria-labelledby="tab-identity" hidden={tab !== "identity"}><BrandForm tenant={tenant} onDraft={setBrand} /></div>
          <div className="panel brand-panel" role="tabpanel" id="panel-domain" aria-labelledby="tab-domain" hidden={tab !== "domain"}><CustomDomain appName={brand.app_name} onState={setDomain} /></div>
          <div className="panel brand-panel" role="tabpanel" id="panel-email" aria-labelledby="tab-email" hidden={tab !== "email"}><OrgEmail appName={brand.app_name} onState={setMail} /></div>
        </div>
        <Preview brand={brand} sender={sender} host={host} focus={tab} />
      </div>
    </>
  );
}
