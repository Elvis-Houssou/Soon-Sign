"use client";

import { useLayoutEffect, useRef, useState } from "react";

/** The list with the item at `from` taken out and put back at `to`. */
export function moved<T>(list: T[], from: number, to: number): T[] {
  const next = [...list];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}

/** Drag and drop inside a list or a grid, by mouse or finger. The other items glide to their new place, also when
 *  the order changes by a button. Items are the container's children, each with a data-key; the container must be
 *  positioned. Offer buttons next to it: dragging is never the only way. */
export function useReorder<T extends HTMLElement>(move: (from: number, to: number) => void, { grid = false } = {}) {
  const box = useRef<T>(null);
  const places = useRef(new Map<string, { x: number; y: number }>());
  const drag = useRef<{ key: string; gx: number; gy: number; x: number; y: number } | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);

  const items = () => [...(box.current?.children ?? [])].filter((el): el is HTMLElement => el instanceof HTMLElement && !!el.dataset.key);

  function follow() {
    const d = drag.current, el = d && items().find((i) => i.dataset.key === d.key);
    if (!d || !el || !box.current) return;
    const b = box.current.getBoundingClientRect();
    el.style.transform = `translate(${d.x - b.left - d.gx - el.offsetLeft}px, ${d.y - b.top - d.gy - el.offsetTop}px)`;
  }

  // offsetLeft/offsetTop ignore transforms: they are the item's real place, even while it moves
  useLayoutEffect(() => {
    const calm = !window.matchMedia || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const next = new Map<string, { x: number; y: number }>();
    for (const el of items()) {
      const key = el.dataset.key!, was = places.current.get(key), now = { x: el.offsetLeft, y: el.offsetTop };
      next.set(key, now);
      if (was && !calm && key !== drag.current?.key && (was.x !== now.x || was.y !== now.y))
        el.animate?.([{ transform: `translate(${was.x - now.x}px, ${was.y - now.y}px)` }, { transform: "none" }],
          { duration: 220, easing: "cubic-bezier(.16,1,.3,1)" });
    }
    places.current = next;
    follow();
  });

  function start(e: React.PointerEvent, key: string) {
    const el = items().find((i) => i.dataset.key === key);
    if (!el || !box.current || e.button !== 0 || drag.current) return;
    e.preventDefault();
    const b = box.current.getBoundingClientRect();
    drag.current = { key, x: e.clientX, y: e.clientY, gx: e.clientX - b.left - el.offsetLeft, gy: e.clientY - b.top - el.offsetTop };
    setDragging(key);
    const id = e.pointerId;
    const onMove = (m: PointerEvent) => {
      const d = drag.current;
      if (!d || m.pointerId !== id || !box.current) return;
      d.x = m.clientX;
      d.y = m.clientY;
      if (m.clientY < 70) window.scrollBy(0, -14);
      else if (m.clientY > window.innerHeight - 70) window.scrollBy(0, 14);
      follow();
      const all = items(), from = all.findIndex((i) => i.dataset.key === key), me = all[from], r = box.current.getBoundingClientRect();
      if (!me) return;
      const cx = d.x - r.left - d.gx + me.offsetWidth / 2, cy = d.y - r.top - d.gy + me.offsetHeight / 2;
      const to = all.findIndex((o, i) => {
        if (i === from) return false;
        if (grid) return cx > o.offsetLeft && cx < o.offsetLeft + o.offsetWidth && cy > o.offsetTop && cy < o.offsetTop + o.offsetHeight;
        const middle = o.offsetTop + o.offsetHeight / 2; // past the middle, so items of unequal heights never flicker
        return i > from ? cy > middle && !(all[i + 1] && cy > all[i + 1].offsetTop + all[i + 1].offsetHeight / 2) : cy < middle;
      });
      if (to >= 0) move(from, to);
    };
    const stop = (u: PointerEvent) => {
      if (u.pointerId !== id) return;
      // on the window: React may take the item out of the page and put it back while it is dragged
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
      const item = items().find((i) => i.dataset.key === key), from = item?.style.transform;
      if (item) {
        item.style.transform = "";
        if (from && window.matchMedia && !window.matchMedia("(prefers-reduced-motion: reduce)").matches)
          item.animate?.([{ transform: from }, { transform: "none" }], { duration: 200, easing: "cubic-bezier(.16,1,.3,1)" });
      }
      drag.current = null;
      setDragging(null);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
  }

  return { box, start, dragging };
}
