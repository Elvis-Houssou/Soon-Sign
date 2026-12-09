import type { Metadata } from "next";

export const metadata: Metadata = { title: "Console Soon Sign" };

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return <div style={{ "--brand": "#1B2FB3" } as React.CSSProperties}>{children}</div>;
}
