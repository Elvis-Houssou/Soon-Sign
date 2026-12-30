"use client";

import gsap from "gsap";
import { useEffect, useRef } from "react";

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

/** Native <dialog>: focus trap and Esc come from the browser. Closes on a click outside;
 *  on phones it is a bottom drawer that closes when dragged down by its handle. */
export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const downOnBackdrop = useRef(false);
  const drag = useRef<{ y: number; t: number } | null>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) { d.style.transform = ""; d.showModal?.() ?? d.setAttribute("open", ""); }
    if (!open && d.open) d.close?.() ?? d.removeAttribute("open");
  }, [open]);

  // the dialog element itself is only hit on its backdrop (.dlg fills it); both press and release must be there,
  // so a signature stroke that ends outside does not close the sheet
  const onPointerDown = (e: React.PointerEvent) => { downOnBackdrop.current = e.target === ref.current; };
  const onClick = (e: React.MouseEvent) => { if (downOnBackdrop.current && e.target === ref.current) onClose(); downOnBackdrop.current = false; };

  const dragStart = (e: React.PointerEvent<HTMLDivElement>) => {
    drag.current = { y: e.clientY, t: performance.now() };
    e.currentTarget.setPointerCapture(e.pointerId);
    if (ref.current) ref.current.style.transition = "none";
  };
  const dragMove = (e: React.PointerEvent) => {
    if (drag.current && ref.current) ref.current.style.transform = `translateY(${Math.max(0, e.clientY - drag.current.y)}px)`;
  };
  const dragEnd = (e: React.PointerEvent) => {
    const d = ref.current, start = drag.current;
    drag.current = null;
    if (!d || !start) return;
    const dy = e.clientY - start.y, speed = dy / Math.max(1, performance.now() - start.t);
    d.style.transition = "transform .2s ease-out";
    if (dy > d.offsetHeight / 3 || (dy > 60 && speed > 0.5)) {
      d.style.transform = "translateY(100%)";
      setTimeout(onClose, 180);
    } else d.style.transform = "";
  };

  return (
    <dialog ref={ref} onClose={onClose} onCancel={onClose} onPointerDown={onPointerDown} onClick={onClick} aria-labelledby="dlg-title">
      {open && (
        <div className="dlg">
          <div className="grab" onPointerDown={dragStart} onPointerMove={dragMove} onPointerUp={dragEnd} onPointerCancel={dragEnd} aria-hidden="true"><span /></div>
          <h2 id="dlg-title">{title}</h2>
          {/* no visible cross: click outside, Esc or drag down; still reachable for keyboard and screen readers */}
          <button type="button" className="sr-close" onClick={onClose}>Fermer</button>
          {children}
        </div>
      )}
    </dialog>
  );
}

export function ErrorText({ children }: { children?: string | null }) {
  return children ? <p className="error" role="alert">{children}</p> : null;
}
