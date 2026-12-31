"use client";

import { useEffect, useRef } from "react";

/** The highlight behind the active item glides to the next one instead of jumping: writes the item's box as CSS
 *  variables on the container, whose ::before (.slide in globals.css) follows them. */
export function useSlider<T extends HTMLElement>(active: string) {
  const ref = useRef<T>(null);
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const place = () => {
      const el = box.querySelector<HTMLElement>(active);
      box.classList.toggle("slide", Boolean(el));
      if (!el) return;
      for (const [k, v] of [["x", el.offsetLeft], ["y", el.offsetTop], ["w", el.offsetWidth], ["h", el.offsetHeight]] as const)
        box.style.setProperty(`--${k}`, `${v}px`);
    };
    place();
    const changed = new MutationObserver(place);
    changed.observe(box, { subtree: true, childList: true, attributeFilter: ["aria-current", "aria-selected", "aria-pressed"] });
    const resized = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(place);
    resized?.observe(box);
    return () => { changed.disconnect(); resized?.disconnect(); };
  }, [active]);
  return ref;
}
