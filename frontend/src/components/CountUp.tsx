"use client";

import gsap from "gsap";
import { useEffect, useRef } from "react";

/** A figure that counts up to its value, then to the next one when it changes. The real value is always in the HTML first. */
export function CountUp({ value, format = String }: { value: number; format?: (n: number) => string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const shown = useRef(0);
  useEffect(() => {
    const el = ref.current;
    if (!el || !window.matchMedia || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const n = { v: shown.current };
    const tween = gsap.to(n, { v: value, duration: 0.9, ease: "power3.out", onUpdate: () => {
      shown.current = n.v;
      el.textContent = format(Math.round(n.v));
    } });
    return () => { tween.kill(); el.textContent = format(value); };
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps -- format is a constant function
  return <span ref={ref}>{format(value)}</span>;
}
