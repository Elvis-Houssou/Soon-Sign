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

type DocMode = "approval" | "read_required" | "receipt";
type Details = {
  document: { title: string; ref: string; page_count: number | null; expires_at: string | null; signature_level: "simple" | "advanced";
    mode: DocMode; status: string };
  signer: { full_name: string; email_masked: string | null; status: string; channel: "email" | "link" | "both" };
  /** Every check must pass: two of them when the signer is reached by email and by phone. */
  verification: { required: boolean; checks: { method: "email_code" | "sms_code" | "whatsapp_code" | "phone_match"; target: string }[] };
  sender: { full_name: string };
  tenant: Brand;
};
type Mode = "draw" | "type" | "import";
type End = { title: string; text?: string; ok?: boolean; download?: string };
const APPROVE = { approval: "Lu et approuvé", read_required: "Lu et approuvé", receipt: "J'ai bien reçu ce document" } as const;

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
  const [justSigned, setJustSigned] = useState(false);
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

  const locked = !d || d.verification.required;
  useEffect(() => {
    if (locked) return;
    loadPdf(`${base}/pdf`).then(setPdf, () => setPdfFailed(true));
  }, [locked, base, attempt, justSigned]);

  // A failed PDF may mean the link died meanwhile: ask the API first, so a 410 shows the end screen.
  const retryPdf = () => api(base).then(() => { setPdfFailed(false); setAttempt((a) => a + 1); }, fail);

  const n = d?.document.page_count ?? 0;
  // Already signed (back on the link later, or a receipt just acknowledged): reading only.
  const done = justSigned || d?.signer.status === "signed";

  // A page counts as read once it has been on screen for a second; each is reported once.
  useEffect(() => {
    if (!n || end) return;
    const timers = new Map<number, ReturnType<typeof setTimeout>>();
    const ratios = new Map<number, number>();
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) ratios.set(Number((e.target as HTMLElement).dataset.page), e.isIntersecting ? e.intersectionRatio : 0);
      // the current page is the most visible one: a page scrolling away still reports ~0.69 and must not win
      let best = 0, bestRatio = 0;
      ratios.forEach((r, p) => { if (r > bestRatio) { best = p; bestRatio = r; } });
      if (best) setCurrent(best);
      for (const e of entries) {
        const p = Number((e.target as HTMLElement).dataset.page);
        if (e.isIntersecting && e.intersectionRatio >= 0.4) {
          if (seen.current.has(p) || timers.has(p)) continue;
          timers.set(p, setTimeout(() => {
            timers.delete(p);
            seen.current.add(p);
            setRead(seen.current.size);
            if (!done) api(`${base}/viewed`, { method: "POST", json: { page: p } }).catch(() => undefined);
          }, 1000));
        } else {
          clearTimeout(timers.get(p));
          timers.delete(p);
        }
      }
    }, { threshold: [0, 0.2, 0.4, 0.6, 0.8, 1] });
    document.querySelectorAll("[data-page]").forEach((el) => io.observe(el));
    return () => { io.disconnect(); timers.forEach(clearTimeout); };
  }, [n, base, end, done]);

  if (end) return <EndScreen end={end} tenant={d?.tenant ?? null} />;
  if (!d) return <main className="sign-col"><p className="muted">Chargement du document…</p></main>;
  if (d.verification.required) return <VerifyScreen d={d} base={base} onVerified={() => api<Details>(base).then(setD, fail)} />;

  const receipt = d.document.mode === "receipt";
  const mustRead = d.document.mode === "read_required" && read < n;
  const signed = (completed: boolean) => {
    if (receipt) { setSheet(null); setJustSigned(true); return; }
    setEnd({ ok: true, title: "Document signé", download: `${base}/pdf`,
      text: completed ? "Tous les signataires ont signé. Une copie signée est envoyée par email à ceux qui en ont un."
        : "Cet exemplaire contient les signatures faites jusqu'ici. Revenez sur ce lien quand tout le monde aura signé pour télécharger la version finale." });
  };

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
          <h1>{done ? `« ${d.document.title} »` : receipt ? `${d.sender.full_name} vous a envoyé « ${d.document.title} »`
            : `${d.sender.full_name} vous invite à signer « ${d.document.title} »`}</h1>
          <div className="meta">
            <span>{n} {n > 1 ? "pages" : "page"}</span>
            <span>{receipt ? "Accusé de réception" : d.document.signature_level === "advanced" ? "Signature avancée, identité vérifiée" : "Signature simple"}</span>
            {d.document.expires_at && !done && <span>À signer avant le {formatDate(d.document.expires_at)}</span>}
          </div>
        </section>
        {done && (
          <div className="received" role="status">
            <Icon name="check" size={18} />
            <span>{receipt ? "Réception confirmée. Vous pouvez lire le document et le télécharger." : "Vous avez signé ce document."}</span>
            <a className="btn ghost small" href={`${base}/pdf`} download>Télécharger mon exemplaire</a>
          </div>
        )}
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
      {!done && <div className="actions">
        <div className="in">
          {receipt ? (<>
            <p className="txt keep">Confirmez que vous avez bien reçu ce document. Vous pourrez le lire ensuite.</p>
            <div className="btns"><button type="button" className="btn" onClick={() => setSheet("sign")}>Accuser réception</button></div>
          </>) : (<>
            <p className={mustRead ? "txt keep" : "txt"}>{mustRead ? `Lisez toutes les pages pour pouvoir signer (${read} sur ${n}).` : d.document.mode === "read_required" ? "Vous avez lu toutes les pages. Vous pouvez signer." : "Vous pouvez lire le document avant de signer, ou signer directement."}</p>
            <div className="btns">
              <button type="button" className="btn quiet" onClick={() => setSheet("refuse")}>Refuser</button>
              {d.document.mode === "approval" && <button type="button" className="btn ghost" onClick={() => setSheet("sign")}>Passer et signer</button>}
              <button type="button" className="btn" disabled={current >= n && mustRead} onClick={next}>{current >= n ? "Signer" : "Page suivante"}</button>
            </div>
          </>)}
        </div>
      </div>}
      <Dialog open={sheet !== null} onClose={() => setSheet(null)}
        title={sheet === "refuse" ? "Refuser de signer" : receipt ? "Accuser réception" : "Signer le document"}>
        {sheet === "sign" && <SignSheet d={d} base={base} read={read} onDone={signed} />}
        {sheet === "refuse" && <RefuseSheet base={base} sender={d.sender.full_name} onCancel={() => setSheet(null)}
          onDone={() => setEnd({ title: "Refus enregistré", text: "Vous avez refusé de signer ce document." })} />}
      </Dialog>
    </div>
  );
}

function SignSheet({ d, base, read, onDone }: { d: Details; base: string; read: number; onDone: (completed: boolean) => void }) {
  const mode0 = d.document.mode;
  const [approved, setApproved] = useState(false);
  const [mode, setMode] = useState<Mode>("draw");
  const [drawn, setDrawn] = useState<string | null>(null);
  const [imported, setImported] = useState<string | null>(null);
  const [fullName, setFullName] = useState(d.signer.full_name);
  const [place, setPlace] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busy = useRef(false);
  const n = d.document.page_count ?? 0;

  function check(): string | null {
    if (!approved) return `Cochez « ${APPROVE[mode0]} » pour signer.`;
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

  const sign = () => run(async () => {
    const sig = mode === "type" ? { typed_name: fullName.trim() } : { signature_png_b64: mode === "draw" ? drawn! : imported! };
    const r = await api<{ status: string; document_status: string }>(`${base}/sign`, { method: "POST", json: {
      approved: true, full_name: fullName.trim(), place: place.trim(), ...sig } });
    onDone(r.document_status === "completed");
  });

  function proceed() {
    const err = check();
    if (err) return setError(err);
    sign();
  }

  return (
    <div className="stack">
      <p className="muted small">{d.document.title}</p>
      <label className="approve">
        <input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} />
        {mode0 === "receipt"
          ? <span><b>J&apos;ai bien reçu ce document</b><br /><span className="small muted">La mention « Reçu le » et la date seront ajoutées à côté de ma signature.</span></span>
          : <span><b>Lu et approuvé</b><br /><span className="small muted">J&apos;ai pris connaissance de ce document et j&apos;en approuve le contenu. Cette mention sera ajoutée à côté de ma signature.</span></span>}
      </label>
      {mode0 === "approval" && read < n && <p className="skipnote">Vous signez sans avoir lu toutes les pages ({read} sur {n}). Ce choix est enregistré dans le dossier de preuve.</p>}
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
          {mode0 === "receipt" ? "Accuser réception" : "Signer le document"}
        </button>
      </div>
    </div>
  );
}

const WAY = {
  email_code: { by: "email", to: "par email à" }, sms_code: { by: "SMS", to: "par SMS au" },
  whatsapp_code: { by: "WhatsApp", to: "par WhatsApp au" }, phone_match: { by: "", to: "" },
} as const;

function VerifyScreen({ d, base, onVerified }: { d: Details; base: string; onVerified: () => void }) {
  const phone = d.verification.checks.find((c) => c.method === "phone_match");
  const codes = d.verification.checks.filter((c) => c.method !== "phone_match");
  const [sent, setSent] = useState(codes.length === 0);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const value = (method: string) => typed[method] ?? "";
  const set = (method: string, v: string) => setTyped((t) => ({ ...t, [method]: v }));
  const ready = codes.every((c) => value(c.method).length === 6) && (!phone || value("phone_match").trim() !== "");
  const [wait, setWait] = useState(0);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function run(fn: () => Promise<void>) {
    if (pending) return;
    setPending(true);
    setError(null);
    try { await fn(); } catch (e) { setError(messageOf(e)); }
    setPending(false);
  }
  const sendCode = () => run(async () => { await api(`${base}/otp`, { method: "POST" }); setSent(true); setWait(60); });
  const confirm = () => run(async () => {
    await api(`${base}/verify`, { method: "POST", json: {
      ...(codes.length > 0 && { code: codes.map((c) => value(c.method)).join("") }), ...(phone && { phone: value("phone_match") }) } });
    onVerified();
  });

  return (
    <div className="signer-page">
      <header className="hdr">
        <div className="brandname"><Logo tenant={d.tenant} size={30} /><span>{d.tenant.app_name}</span></div>
        <span className="secure"><Icon name="lock" size={16} />Connexion sécurisée</span>
      </header>
      <main className="center-page" style={{ minHeight: "auto", paddingTop: 48 }}>
        <form className="card stack verify" style={{ maxWidth: 440 }} onSubmit={(e) => { e.preventDefault(); if (sent) confirm(); else sendCode(); }}>
          <h1 style={{ fontSize: "1.3rem" }}>Confirmez que vous êtes {d.signer.full_name}</h1>
          <p className="muted">{d.sender.full_name} vous a envoyé « {d.document.title} ». Pour le protéger, nous vérifions que ce lien
            est bien ouvert par son destinataire.</p>
          {!sent && <>
            <p>Nous allons envoyer {codes.length > 1 ? "deux codes à 6 chiffres :" : "un code à 6 chiffres"}{codes.length === 1 && <> {WAY[codes[0].method].to} <b>{codes[0].target}</b></>}{codes.length === 1 && "."}</p>
            {codes.length > 1 && <ul className="codes">{codes.map((c) => <li key={c.method}><Icon name={c.method === "email_code" ? "mail" : "chat"} size={18} /><span>{WAY[c.method].to} <b>{c.target}</b></span></li>)}</ul>}
          </>}
          {sent && codes.map((c, i) => (
            <div key={c.method} className="field">
              <label htmlFor={c.method}>{codes.length > 1 ? `Code reçu par ${WAY[c.method].by}` : "Code à 6 chiffres"}</label>
              <input className="input otp-input" id={c.method} inputMode="numeric" autoComplete="one-time-code" maxLength={6} pattern="[0-9]{6}"
                value={value(c.method)} onChange={(e) => set(c.method, e.target.value.replace(/\D/g, "").slice(0, 6))} autoFocus={i === 0} />
              <span className="hint">Envoyé {WAY[c.method].to} {c.target}.</span>
            </div>
          ))}
          {sent && phone && (
            <div className="field">
              <label htmlFor="vphone">Votre numéro de téléphone</label>
              <input className="input" id="vphone" type="tel" inputMode="tel" autoComplete="tel" maxLength={40} placeholder="07 00 00 00 00"
                value={value("phone_match")} onChange={(e) => set("phone_match", e.target.value)} autoFocus={codes.length === 0} />
              <span className="hint">Celui sur lequel vous avez reçu ce lien (il se termine par {phone.target.slice(-2)}).</span>
            </div>
          )}
          <ErrorText>{error}</ErrorText>
          <button type="submit" className="btn" disabled={pending || (sent && !ready)} aria-busy={pending || undefined}>
            {sent ? "Ouvrir le document" : codes.length > 1 ? "Recevoir les codes" : "Recevoir le code"}
          </button>
          {sent && codes.length > 0 && (
            <button type="button" className="btn quiet small" disabled={wait > 0 || pending} onClick={sendCode}>
              Renvoyer {codes.length > 1 ? "les codes" : "le code"}{wait > 0 ? ` (${wait} s)` : ""}
            </button>
          )}
        </form>
      </main>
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
        {end.download && <a className="btn ghost" href={end.download} download>Télécharger mon exemplaire</a>}
        <p className="hint">Vous pouvez fermer cette page.</p>
      </div>
    </main>
  );
}
