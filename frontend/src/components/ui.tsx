"use client";

import gsap from "gsap";
import { useEffect, useRef } from "react";
import { Icon } from "./Icon";

/** Toast of maquettes/app.js: one live region, GSAP fade unless reduced motion. */
export function toast(msg: string) {
  let el = document.querySelector<HTMLDivElement>(".toast");
  if (!el) {
    el = document.createElement("div");
    el.className = "toast";
    el.setAttribute("role", "status");
    document.body.append(el);
  }
  el.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7"/></svg>';
  el.append(msg);
  gsap.killTweensOf(el);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.style.opacity = "1";
    setTimeout(() => el && (el.style.opacity = "0"), 2500);
  } else gsap.timeline().to(el, { opacity: 1, y: -6, duration: 0.25 }).to(el, { opacity: 0, y: 0, duration: 0.3, delay: 2.2 });
}

export const useToast = () => toast;

export function SubmitButton({ pending, children, className = "btn", ...rest }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { pending: boolean }) {
  return (
    <button type="submit" className={className} {...rest} disabled={pending || rest.disabled} aria-busy={pending || undefined}>
      {children}
    </button>
  );
}

export function Badge({ label, cls }: { label: string; cls: string }) {
  return <span className={`badge ${cls}`}>{label}</span>;
}

/** Native <dialog>: focus trap, Esc and backdrop come from the browser. */
export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal?.() ?? d.setAttribute("open", "");
    if (!open && d.open) d.close?.() ?? d.removeAttribute("open");
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onCancel={onClose} aria-labelledby="dlg-title">
      {open && (
        <div className="dlg">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2 id="dlg-title">{title}</h2>
            <button type="button" className="btn quiet" onClick={onClose} aria-label="Fermer"><Icon name="x" /></button>
          </div>
          {children}
        </div>
      )}
    </dialog>
  );
}

export function ErrorText({ children }: { children?: string | null }) {
  return children ? <p className="error" role="alert">{children}</p> : null;
}
