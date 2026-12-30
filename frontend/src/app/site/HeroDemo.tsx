"use client";

import gsap from "gsap";
import { useEffect, useRef } from "react";

/** The one moment of the home page: stamp, then the signature draws itself, then « Signé ». */
export function HeroDemo() {
  const root = useRef<HTMLDivElement>(null);
  const tl = useRef<gsap.core.Timeline>(undefined);

  function play() {
    const el = root.current;
    if (!el || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const q = (s: string) => el.querySelector(s);
    const paths = [...el.querySelectorAll<SVGPathElement>(".sig path")];
    paths.forEach((p) => { const l = p.getTotalLength?.() ?? 300; gsap.set(p, { strokeDasharray: l, strokeDashoffset: l }); });
    gsap.set([q(".stamp"), q(".proof"), q(".done")], { clearProps: "all" });
    return gsap.timeline({ delay: 1.3 }) // after the page entrance (SiteMotion)
      .from(q(".stamp"), { scale: 1.9, opacity: 0, rotate: -16, duration: 0.35, ease: "power3.in" })
      .to(q(".page"), { x: 2, duration: 0.05, yoyo: true, repeat: 3 })
      .to(paths[0], { strokeDashoffset: 0, duration: 1.1, ease: "power1.inOut" }, "+=0.15")
      .to(paths[1], { strokeDashoffset: 0, duration: 0.35, ease: "power2.out" })
      .from(q(".proof"), { opacity: 0, duration: 0.4 })
      .from(q(".done"), { opacity: 0, y: 14, scale: 0.9, duration: 0.4, ease: "back.out(2)" }, "+=0.2");
  }

  function replay() {
    tl.current?.progress(1).kill(); // only this demo: the page's scroll reveals keep running
    tl.current = play();
  }

  useEffect(() => {
    tl.current = play();
    return () => { tl.current?.kill(); };
  }, []);

  return (
    <div className="demo" ref={root} aria-label="Animation : un document reçoit le cachet Lu et approuvé puis une signature">
      <div className="page">
        <p className="ttl">Contrat de prestation 2027</p>
        {[100, 100, 82, 100, 66, 100, 90, 48].map((w, i) => <div key={i} className="ln" style={{ width: `${w}%` }} />)}
        <div className="foot">
          <div className="stamp">Lu et approuvé<small>Abidjan, le 8 décembre 2026</small></div>
          <svg className="sig" viewBox="0 0 180 80" aria-hidden="true">
            <g fill="none" stroke="#1B2FB3" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 58C18 22 36 14 32 50C30 66 44 38 54 44C62 49 56 62 66 58C75 54 78 36 85 41C92 46 86 60 97 55C110 49 118 28 127 43C133 53 140 58 162 38" />
              <path d="M18 70C62 64 118 63 174 57" />
            </g>
          </svg>
          <div className="proof">Koffi Yao, signé le 08/12/2026 à 14:32. Réf. SS-2026-04813</div>
        </div>
      </div>
      <div className="done"><i><svg viewBox="0 0 24 24" fill="none" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7" /></svg></i>Signé en 3 minutes</div>
      <button className="btn quiet replay" type="button" onClick={replay}>Rejouer</button>
    </div>
  );
}
