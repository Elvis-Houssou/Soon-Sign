"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchLatestPdf, loadPdf, type PDFDocumentProxy } from "@/lib/pdf";
import type { CreatedDoc } from "@/lib/types";
import { emptyDraft } from "./draft";
import { StepPages } from "./StepPages";
import { StepPlacement } from "./StepPlacement";
import { StepRecap } from "./StepRecap";
import { StepSigners } from "./StepSigners";
import { StepSource } from "./StepSource";

const STEPS = ["Document", "Signataires", "Emplacement", "Envoi"];

export function Wizard() {
  const [step, setStep] = useState(1);
  const [doc, setDoc] = useState<CreatedDoc | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [pagesOk, setPagesOk] = useState(false);
  const [version, setVersion] = useState(0);
  const [draft, setDraft] = useState(emptyDraft);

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
        {doc && <Link className="btn quiet" href="/">Garder en brouillon</Link>}
      </div>
      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s} aria-current={step === i + 1 ? "step" : undefined} className={step > i + 1 ? "done" : undefined}><span>{i + 1}</span>{s}</li>
        ))}
      </ol>
      <div className="stage">
        {step === 1 && !doc && <StepSource onCreated={setDoc} />}
        {step === 1 && doc && !pagesOk && (
          <StepPages key={version} docId={doc.id} pageCount={doc.page_count} pdf={pdf}
            onDone={(changed) => { if (changed) { setPdf(null); setVersion((v) => v + 1); } setPagesOk(true); setStep(2); }} />
        )}
        {step === 2 && doc && <StepSigners initial={draft} onBack={() => { setPagesOk(false); setStep(1); }} onNext={(d) => { setDraft(d); setStep(3); }} />}
        {step === 3 && doc && <StepPlacement initial={draft} pdf={pdf} pageCount={doc.page_count} onBack={() => setStep(2)} onNext={(d) => { setDraft(d); setStep(4); }} />}
        {step === 4 && doc && <StepRecap doc={doc} initial={draft} onBack={() => setStep(3)} />}
      </div>
    </>
  );
}
