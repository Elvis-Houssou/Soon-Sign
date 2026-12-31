"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitText } from "gsap/SplitText";
import { useLayoutEffect } from "react";

/**
 * The home page's motion: one orchestrated entrance for the hero, then each section unfolds as it scrolls in.
 * The elements start hidden in CSS (same list as HIDDEN in globals.css) so nothing flashes before this runs;
 * with reduced motion nothing is hidden and nothing moves.
 */
export function SiteMotion() {
  useLayoutEffect(() => {
    const site = document.querySelector<HTMLElement>(".site");
    if (!site || !window.matchMedia) return;
    gsap.registerPlugin(ScrollTrigger, SplitText);
    const q = gsap.utils.selector(site);
    const bar = q(".nav-bar")[0];
    const sticky = ScrollTrigger.create({ start: 10, end: "max", onToggle: (s) => bar?.classList.toggle("scrolled", s.isActive) });

    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const words = (el: Element) => SplitText.create(el, { type: "words", mask: "words" }).words;
      const inView = (trigger: Element, start = "top 82%") => ({ trigger, start, once: true });

      // hero: menu, title word by word, text, buttons, then the document
      gsap.set(q(".hero h1"), { autoAlpha: 1 });
      gsap.timeline({ defaults: { ease: "power3.out" } })
        .from(q(".nav-top"), { autoAlpha: 0, y: -14, duration: 0.6 })
        .from(words(q(".hero h1")[0]), { yPercent: 110, duration: 0.9, ease: "power4.out", stagger: 0.05 }, 0.1)
        .from(q(".hero .lead"), { autoAlpha: 0, y: 18, duration: 0.7 }, "-=0.5")
        .from(q(".hero .cta > *"), { autoAlpha: 0, y: 14, duration: 0.5, stagger: 0.08 }, "-=0.45")
        .from(q(".demo"), { autoAlpha: 0, y: 40, scale: 0.96, duration: 1, ease: "expo.out" }, 0.35);
      gsap.to(q(".demo .page"), { y: -36, ease: "none", scrollTrigger: { trigger: q(".hero")[0], start: "top top", end: "bottom top", scrub: true } });

      // section titles rise word by word, their subtitle follows
      for (const h of q("section.block h2, .end h2")) {
        gsap.set(h, { autoAlpha: 1 });
        gsap.from(words(h), { yPercent: 110, duration: 0.8, ease: "power4.out", stagger: 0.04, scrollTrigger: inView(h, "top 88%") });
      }
      for (const s of q("section.block .sub"))
        gsap.from(s, { autoAlpha: 0, y: 16, duration: 0.7, delay: 0.2, ease: "power3.out", scrollTrigger: inView(s, "top 90%") });

      // the three steps, one after the other, their top rule drawing from the left
      gsap.timeline({ scrollTrigger: inView(q(".how")[0]) })
        .from(q(".how li"), { autoAlpha: 0, y: 32, duration: 0.8, ease: "power3.out", stagger: 0.16 })
        .from(q(".how li"), { "--rule": 0, duration: 0.9, ease: "power2.inOut", stagger: 0.16 }, 0);

      // the proof list is ticked line by line; the certificate slides in and fills its rows
      gsap.timeline({ scrollTrigger: inView(q(".proof-list")[0]) })
        .from(q(".proof-list li"), { autoAlpha: 0, x: -18, duration: 0.6, ease: "power3.out", stagger: 0.09 })
        .from(q(".proof-list svg"), { scale: 0, duration: 0.45, ease: "back.out(3)", stagger: 0.09 }, 0.15);
      gsap.timeline({ scrollTrigger: inView(q(".cert")[0]) })
        .from(q(".cert"), { autoAlpha: 0, x: 48, rotate: 1.5, duration: 0.9, ease: "expo.out" })
        .from(q(".cert dt, .cert dd"), { autoAlpha: 0, y: 6, duration: 0.35, stagger: 0.035 }, 0.3);

      gsap.from(q(".wl > *"), { autoAlpha: 0, y: 28, duration: 0.8, ease: "power3.out", stagger: 0.14, scrollTrigger: inView(q(".wl")[0]) });
      gsap.from(q(".plan"), { autoAlpha: 0, y: 52, duration: 0.9, ease: "expo.out", stagger: 0.12, clearProps: "transform", scrollTrigger: inView(q(".plans")[0]) });
      // the plan below slides into the one above: Business contains Starter, Entreprise contains both
      gsap.from(q(".layer"), { autoAlpha: 0, xPercent: -60, duration: 0.8, ease: "expo.out", stagger: 0.12, delay: 0.3, scrollTrigger: inView(q(".plans")[0]) });
      gsap.from(q(".faq details"), { autoAlpha: 0, y: 16, duration: 0.6, ease: "power3.out", stagger: 0.08, scrollTrigger: inView(q(".faq")[0], "top 88%") });
      gsap.from(q(".end"), { autoAlpha: 0, y: 36, scale: 0.95, duration: 1, ease: "expo.out", scrollTrigger: inView(q(".end")[0], "top 90%") });
    });
    return () => { mm.revert(); sticky.kill(); };
  }, []);
  return null;
}
