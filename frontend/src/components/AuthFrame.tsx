import type { Brand } from "@/lib/types";
import { Logo, SoonSymbol } from "./Logo";

/** Split screen of maquettes/connexion.html: brand side + form side. */
export function AuthFrame({ tenant, subtitle, children }: { tenant: Brand | null; subtitle?: string; children: React.ReactNode }) {
  return (
    <div className="split">
      <aside className="brandside">
        <div className="who">
          <span>{tenant ? <Logo tenant={tenant} size={44} /> : <SoonSymbol size={44} />}</span>
          <span>{tenant?.app_name ?? "Soon Sign"}</span>
        </div>
        <blockquote>Vos documents signés, rangés et prouvés, au même endroit.</blockquote>
        <svg className="trace" viewBox="0 0 100 100" aria-hidden="true">
          <path d="M68 31C61 22 36 22 36 37C36 51 64 48 64 63C64 79 37 79 30 69" fill="none" stroke="#fff" strokeWidth={9} strokeLinecap="round" />
        </svg>
        {tenant && <div className="by">avec <b>soon sign</b></div>}
      </aside>
      <main className="formside">
        <div className="form">
          {subtitle && <p className="muted">{subtitle}</p>}
          {children}
        </div>
      </main>
    </div>
  );
}
