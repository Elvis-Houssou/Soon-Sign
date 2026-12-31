import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { moved, useReorder } from "./useReorder";

function List() {
  const [keys, setKeys] = useState(["a", "b", "c"]);
  const { box, start } = useReorder<HTMLUListElement>((f, t) => setKeys((k) => moved(k, f, t)));
  return <ul ref={box}>{keys.map((k) => <li key={k} data-key={k} onPointerDown={(e) => start(e, k)}>{k}</li>)}</ul>;
}

// jsdom has no layout: rows of 100 px, "b" is 300 px high
const height = (el: HTMLElement) => (el.dataset.key === "b" ? 300 : 100);
beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, "offsetHeight", { configurable: true, get() { return height(this); } });
  Object.defineProperty(HTMLElement.prototype, "offsetTop", { configurable: true, get() {
    let y = 0;
    for (let p = (this as HTMLElement).previousElementSibling as HTMLElement | null; p; p = p.previousElementSibling as HTMLElement | null) y += height(p);
    return y;
  } });
});
const order = () => screen.getAllByRole("listitem").map((l) => l.textContent).join("");
const ptr = (clientY: number) => ({ pointerId: 1, button: 0, clientX: 0, clientY });

describe("réordonner en glissant", () => {
  it("moved", () => {
    expect(moved(["a", "b", "c"], 0, 2)).toEqual(["b", "c", "a"]);
    expect(moved(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
  });

  it("change de place au milieu du voisin, sans aller-retour avec un voisin plus haut", () => {
    render(<List />);
    fireEvent.pointerDown(screen.getByText("a"), ptr(50));
    fireEvent.pointerMove(window, ptr(200));
    expect(order()).toBe("abc");
    fireEvent.pointerMove(window, ptr(260));
    expect(order()).toBe("bac");
    fireEvent.pointerMove(window, ptr(262)); // still over the tall one: it stays
    expect(order()).toBe("bac");
    fireEvent.pointerMove(window, ptr(490));
    expect(order()).toBe("bca");
    fireEvent.pointerUp(window, ptr(490));
    fireEvent.pointerMove(window, ptr(10));
    expect(order()).toBe("bca");
    expect(screen.getByText("a").style.transform).toBe("");
  });
});
