"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Icon } from "@/components/Icon";
import { fetchLatestPdf, loadPdf, type PDFDocumentProxy } from "@/lib/pdf";
import type { CreatedDoc } from "@/lib/types";
import { emptyDraft, type Phones } from "./draft";
import { StepPages } from "./StepPages";
import { StepPlacement } from "./StepPlacement";
import { StepRecap } from "./StepRecap";
import { StepSigners } from "./StepSigners";
import { StepSource } from "./StepSource";

const STEPS = ["Document", "Signataires", "Emplacement", "Envoi"];

export function Wizard({ phones }: { phones?: Phones }) {
  const [step, setStep] = useState(1);
  const [from, setFrom] = useState(1);
  if (from !== step) setFrom(step);
  const [back, setBack] = useState(false);
  if (from !== step && back !== step < from) setBack(step < from);
  const [doc, setDoc] = useState<CreatedDoc | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [pagesOk, setPagesOk] = useState(false);
  const [version, setVersion] = useState(0);
  const [draft, setDraft] = useState(emptyDraft);
  const [sent, setSent] = useState(false);
  const goTo = (n: number) => { if (n === 1) setPagesOk(false); setStep(n); };

  useEffect(() => {
    if (!doc) return;
    let live = true;
    fetchLatestPdf(doc.id).then(loadPdf).then((p) => {
      if (!live) return;
      setPdf(p);
      setDoc((d) => (d && d.page_count !== p.numPages ? { ...d, page_count: p.numPages } : d));
    }, (e) => console.error("Chargement du PDF impossible", e));
    return () => { live = false; };
  }, [doc?.id, version]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <div className="top">
        <div><h1>Nouveau document</h1>{doc && <p className="muted">{doc.title} · {doc.ref}</p>}</div>
        {doc && !sent && <Link className="btn quiet" href="/">Garder en brouillon</Link>}
      </div>
      <ol className="steps" style={{ "--at": step - 1 } as React.CSSProperties}>
        {STEPS.map((s, i) => (
          <li key={s} aria-current={step === i + 1 && !sent ? "step" : undefined} className={step > i + 1 || sent ? "done" : undefined}>
            {step > i + 1 && !sent
              ? <button type="button" onClick={() => goTo(i + 1)}><span><Icon name="check" size={14} /></span>{s}</button>
              : <><span>{sent ? <Icon name="check" size={14} /> : i + 1}</span>{s}</>}
          </li>
        ))}
      </ol>
      <div className={back ? "stage back" : "stage"} key={step}>
        {step === 1 && !doc && <StepSource onCreated={setDoc} />}
        {step === 1 && doc && !pagesOk && (
          <StepPages key={version} docId={doc.id} pageCount={doc.page_count} pdf={pdf}
            onDone={(changed) => { if (changed) { setPdf(null); setVersion((v) => v + 1); } setPagesOk(true); setStep(2); }} />
        )}
        {step === 2 && doc && <StepSigners phones={phones} initial={draft} onChange={setDraft} onBack={() => goTo(1)} onNext={(d) => { setDraft(d); setStep(3); }} />}
        {step === 3 && doc && <StepPlacement initial={draft} onChange={setDraft} pdf={pdf} pageCount={doc.page_count} onBack={() => setStep(2)} onNext={(d) => { setDraft(d); setStep(4); }} />}
        {step === 4 && doc && <StepRecap doc={doc} initial={draft} onChange={setDraft} onBack={() => setStep(3)} onEdit={goTo} onSent={() => setSent(true)} />}
      </div>
    </>
  );
}
