"use client";

import gsap from "gsap";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { Logo } from "@/components/Logo";
import { PdfPage } from "@/components/PdfPage";
import { Dialog, ErrorText } from "@/components/ui";
import { api, ApiError, messageOf } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { loadPdf, type PDFDocumentProxy } from "@/lib/pdf";
import type { Brand } from "@/lib/types";
import { imageToB64, SignaturePad } from "./SignaturePad";

type Details = {
  document: { title: string; ref: string; page_count: number; expires_at: string | null; signature_level: "simple" | "advanced" };
  signer: { full_name: string; email_masked: string };
  sender: { full_name: string };
  tenant: Brand;
};
type Mode = "draw" | "type" | "import";
type End = { title: string; text?: string; ok?: boolean };

const ZOOMS = [1, 1.5, 2];
const reduced = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export function SignFlow({ token }: { token: string }) {
  const base = `/api/sign/${token}`;
  const [d, setD] = useState<Details | null>(null);
  const [end, setEnd] = useState<End | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [current, setCurrent] = useState(1);
  const [read, setRead] = useState(0);
  const [zoom, setZoom] = useState(0);
  const [baseW, setBaseW] = useState(680);
  const [sheet, setSheet] = useState<"sign" | "refuse" | null>(null);
  const seen = useRef(new Set<number>());

  const [pdfFailed, setPdfFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const fail = (e: unknown) => {
    const gone = e instanceof ApiError && (e.status === 404 || e.status === 410);
    setEnd(gone ? { title: "Ce lien n'est plus valide", text: messageOf(e) } : { title: messageOf(e) });
  };

  useEffect(() => {
    setBaseW(Math.min(680, window.innerWidth - 32));
    api<Details>(base).then(setD, fail);
  }, [base]);

  useEffect(() => {
    if (!d) return;
    loadPdf(`${base}/pdf`).then(setPdf, () => setPdfFailed(true));
  }, [d, base, attempt]);

  // A failed PDF may mean the link died meanwhile: ask the API first, so a 410 shows the end screen.
  const retryPdf = () => api(base).then(() => { setPdfFailed(false); setAttempt((a) => a + 1); }, fail);

  const n = d?.document.page_count ?? 0;

  // A page counts as read once it has been on screen for a second; each is reported once.
  useEffect(() => {
    if (!n || end) return;
    const timers = new Map<number, ReturnType<typeof setTimeout>>();
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        const p = Number((e.target as HTMLElement).dataset.page);
        if (e.isIntersecting && e.intersectionRatio >= 0.4) {
          setCurrent(p);
          if (seen.current.has(p) || timers.has(p)) continue;
          timers.set(p, setTimeout(() => {
            timers.delete(p);
            seen.current.add(p);
            setRead(seen.current.size);
            api(`${base}/viewed`, { method: "POST", json: { page: p } }).catch(() => undefined);
          }, 1000));
        } else {
          clearTimeout(timers.get(p));
          timers.delete(p);
        }
      }
    }, { threshold: [0, 0.4, 0.7] });
    document.querySelectorAll("[data-page]").forEach((el) => io.observe(el));
    return () => { io.disconnect(); timers.forEach(clearTimeout); };
  }, [n, base, end]);

  if (end) return <EndScreen end={end} tenant={d?.tenant ?? null} />;
  if (!d) return <main className="sign-col"><p className="muted">Chargement du document…</p></main>;

  const width = Math.round(baseW * ZOOMS[zoom]);
  const next = () => {
    if (current >= n) return setSheet("sign");
    document.querySelector(`[data-page="${current + 1}"]`)?.scrollIntoView({ behavior: reduced() ? "auto" : "smooth" });
  };

  return (
    <div className="signer-page">
      <header className="hdr">
        <div className="brandname"><Logo tenant={d.tenant} size={30} /><span>{d.tenant.app_name}</span></div>
        <span className="secure"><Icon name="lock" size={16} />Connexion sécurisée</span>
      </header>
      <main className="sign-col">
        <section className="ask">
          <h1>{d.sender.full_name} vous invite à signer « {d.document.title} »</h1>
          <div className="meta">
            <span>{n} {n > 1 ? "pages" : "page"}</span>
            <span>{d.document.signature_level === "advanced" ? "Signature avancée, code par email" : "Signature simple"}</span>
            {d.document.expires_at && <span>À signer avant le {formatDate(d.document.expires_at)}</span>}
          </div>
        </section>
        <div className="progress" aria-live="polite">
          <span>Page {current} sur {n}</span>
          <span>Pages lues <b>{read} sur {n}</b></span>
          <span className="row" style={{ gap: 4, marginLeft: "auto" }}>
            <button type="button" className="btn quiet small" aria-label="Réduire" disabled={zoom === 0} onClick={() => setZoom(zoom - 1)}>−</button>
            <button type="button" className="btn quiet small" aria-label="Agrandir" disabled={zoom === ZOOMS.length - 1} onClick={() => setZoom(zoom + 1)}>+</button>
          </span>
        </div>
        {pdfFailed && (
          <div className="pdf-error" role="alert">
            <p>Le document n&apos;a pas pu être chargé. Vérifiez votre connexion.</p>
            <button type="button" className="btn ghost" onClick={retryPdf}>Réessayer</button>
          </div>
        )}
        <div className="sign-pages">
          {Array.from({ length: n }, (_, i) => (
            <article key={i} data-page={i + 1} className="sign-page">
              <PdfPage pdf={pdf} page={i + 1} width={width} lazy label={`Page ${i + 1} sur ${n}`} />
            </article>
          ))}
        </div>
      </main>
      <div className="actions">
        <div className="in">
          <p className="txt">Vous pouvez lire le document avant de signer, ou signer directement.</p>
          <div className="btns">
            <button type="button" className="btn quiet" onClick={() => setSheet("refuse")}>Refuser</button>
            <button type="button" className="btn ghost" onClick={() => setSheet("sign")}>Passer et signer</button>
            <button type="button" className="btn" onClick={next}>{current >= n ? "Signer" : "Page suivante"}</button>
          </div>
        </div>
      </div>
      <Dialog open={sheet !== null} onClose={() => setSheet(null)} title={sheet === "refuse" ? "Refuser de signer" : "Signer le document"}>
        {sheet === "sign" && <SignSheet d={d} base={base} read={read} onDone={(completed) => setEnd({ ok: true, title: "Document signé",
          text: completed ? "Tous les signataires ont signé. Vous recevrez votre copie signée par email." : "Vous recevrez votre copie signée par email." })} />}
        {sheet === "refuse" && <RefuseSheet base={base} sender={d.sender.full_name} onCancel={() => setSheet(null)}
          onDone={() => setEnd({ title: "Refus enregistré", text: "Vous avez refusé de signer ce document." })} />}
      </Dialog>
    </div>
  );
}

function SignSheet({ d, base, read, onDone }: { d: Details; base: string; read: number; onDone: (completed: boolean) => void }) {
  const advanced = d.document.signature_level === "advanced";
  const [step, setStep] = useState<"form" | "code">("form");
  const [approved, setApproved] = useState(false);
  const [mode, setMode] = useState<Mode>("draw");
  const [drawn, setDrawn] = useState<string | null>(null);
  const [imported, setImported] = useState<string | null>(null);
  const [fullName, setFullName] = useState(d.signer.full_name);
  const [place, setPlace] = useState("");
  const [code, setCode] = useState("");
  const [wait, setWait] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);
  const n = d.document.page_count;

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  function check(): string | null {
    if (!approved) return "Cochez « Lu et approuvé » pour signer.";
    if (mode === "draw" && !drawn) return "Signez dans le cadre avec le doigt ou la souris.";
    if (mode === "import" && !imported) return "Importez une image de votre signature.";
    if (!fullName.trim()) return "Indiquez votre nom complet.";
    if (!place.trim()) return "Indiquez où vous signez (ville).";
    return null;
  }

  async function run(fn: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setPending(true);
    setError(null);
    try { await fn(); } catch (e) { setError(messageOf(e)); }
    busy.current = false;
    setPending(false);
  }

  const sendCode = () => run(async () => {
    await api(`${base}/otp`, { method: "POST" });
    setStep("code");
    setWait(60);
  });

  const sign = () => run(async () => {
    const sig = mode === "type" ? { typed_name: fullName.trim() } : { signature_png_b64: mode === "draw" ? drawn! : imported! };
    const r = await api<{ status: string; document_status: string }>(`${base}/sign`, { method: "POST", json: {
      approved: true, full_name: fullName.trim(), place: place.trim(), ...sig, ...(advanced ? { otp: code } : {}) } });
    onDone(r.document_status === "completed");
  });

  function proceed() {
    const err = check();
    if (err) return setError(err);
    if (advanced) sendCode(); else sign();
  }

  if (step === "code") return (
    <div className="stack">
      <h3>Confirmez avec le code reçu</h3>
      <p className="muted small">Nous avons envoyé un code à 6 chiffres à {d.signer.email_masked}.</p>
      <div className="field">
        <label htmlFor="otp">Code à 6 chiffres</label>
        <input className="input otp-input" id="otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="[0-9]{6}"
          value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} autoFocus />
        <ErrorText>{error}</ErrorText>
      </div>
      <button type="button" className="btn quiet small" disabled={wait > 0 || pending} onClick={sendCode}>
        Renvoyer le code{wait > 0 ? ` (${wait} s)` : ""}
      </button>
      <div className="foot-btns">
        <button type="button" className="btn ghost" onClick={() => { setStep("form"); setError(null); }}>Retour</button>
        <button type="button" className="btn" disabled={pending || code.length !== 6} aria-busy={pending || undefined} onClick={sign}>Signer le document</button>
      </div>
    </div>
  );

  return (
    <div className="stack">
      <p className="muted small">{d.document.title}</p>
      <label className="approve">
        <input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
        <span><b>Lu et approuvé</b><br /><span className="small muted">J&apos;ai pris connaissance de ce document et j&apos;en approuve le contenu. Cette mention sera ajoutée à côté de ma signature.</span></span>
      </label>
      {read < n && <p className="skipnote">Vous signez sans avoir lu toutes les pages ({read} sur {n}). Ce choix est enregistré dans le dossier de preuve.</p>}
      <div className="tabs" role="tablist">
        {([["draw", "Dessiner"], ["type", "Écrire"], ["import", "Importer"]] as const).map(([m, label]) => (
          <button key={m} type="button" role="tab" aria-selected={mode === m} onClick={() => setMode(m)}>{label}</button>
        ))}
      </div>
      {mode === "draw" && <SignaturePad onChange={setDrawn} />}
      {mode === "type" && <div className="typed" data-testid="typed">{fullName.trim() || "Votre nom"}</div>}
      {mode === "import" && (
        <div className="field">
          <label htmlFor="sigimg">Image de votre signature (JPG ou PNG, sur fond blanc)</label>
          <input className="input" id="sigimg" type="file" accept="image/jpeg,image/png" onChange={async (e) => {
            const f = e.target.files?.[0];
            setImported(null);
            if (!f) return;
            try {
              const b64 = await imageToB64(f);
              if (!b64) throw new Error();
              setImported(b64);
            } catch { setError("Cette image est illisible. Essayez une autre photo de votre signature."); }
          }} />
          {/* eslint-disable-next-line @next/next/no-img-element -- local preview */}
          {imported && <img className="sigpreview" src={`data:image/png;base64,${imported}`} alt="Aperçu de la signature importée" />}
        </div>
      )}
      <div className="row2">
        <div className="field"><label htmlFor="fullname">Nom complet</label>
          <input className="input" id="fullname" autoComplete="name" maxLength={100} value={fullName} onChange={(e) => setFullName(e.target.value)} /></div>
        <div className="field"><label htmlFor="place">Fait à</label>
          <input className="input" id="place" autoComplete="address-level2" maxLength={100} placeholder="Abidjan" value={place} onChange={(e) => setPlace(e.target.value)} /></div>
      </div>
      <ErrorText>{error}</ErrorText>
      <div className="foot-btns">
        <button type="button" className="btn" disabled={pending} aria-busy={pending || undefined} onClick={proceed}>
          {advanced ? "Continuer" : "Signer le document"}
        </button>
      </div>
      {advanced && <p className="hint" style={{ textAlign: "center" }}>Un code de confirmation vous sera envoyé par email.</p>}
    </div>
  );
}

function RefuseSheet({ base, sender, onCancel, onDone }: { base: string; sender: string; onCancel: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    if (pending) return;
    if (reason.trim().length < 5) return setError("Expliquez en quelques mots pourquoi vous refusez (5 caractères minimum).");
    setPending(true);
    setError(null);
    try {
      await api(`${base}/refuse`, { method: "POST", json: { reason: reason.trim() } });
      onDone();
    } catch (e) {
      setError(messageOf(e));
      setPending(false);
    }
  }

  return (
    <div className="stack">
      <p className="muted small">{sender} sera prévenu·e avec votre motif.</p>
      <div className="field">
        <label htmlFor="reason">Motif du refus</label>
        <textarea className="input" id="reason" rows={4} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)}
          placeholder="Ex. : le montant de l'article 7 ne correspond pas à notre accord." />
      </div>
      <ErrorText>{error}</ErrorText>
      <div className="foot-btns">
        <button type="button" className="btn ghost" onClick={onCancel}>Annuler</button>
        <button type="button" className="btn danger" disabled={pending} onClick={send}>Envoyer le refus</button>
      </div>
    </div>
  );
}

function EndScreen({ end, tenant }: { end: End; tenant: Brand | null }) {
  const check = useRef<SVGPathElement>(null);
  useEffect(() => {
    if (!end.ok || !check.current || reduced()) return;
    gsap.fromTo(check.current, { strokeDasharray: 24, strokeDashoffset: 24 }, { strokeDashoffset: 0, duration: 0.6, ease: "power2.out", delay: 0.15 });
  }, [end.ok]);
  return (
    <main className="center-page">
      <div className="card stack" style={{ maxWidth: 460, textAlign: "center", justifyItems: "center" }}>
        {tenant && <Logo tenant={tenant} size={36} />}
        {end.ok && (
          <div className="ok-badge"><svg viewBox="0 0 24 24" width="30" height="30" fill="none" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path ref={check} d="M5 12.5l4.5 4.5L19 7" /></svg></div>
        )}
        <h1 style={{ fontSize: "1.4rem" }}>{end.title}</h1>
        {end.text && <p className="muted">{end.text}</p>}
        <p className="hint">Vous pouvez fermer cette page.</p>
      </div>
    </main>
  );
}
