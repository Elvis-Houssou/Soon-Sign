import type { Brand } from "@/lib/types";

/** Tenant logo: the uploaded image, else the monogram circle of maquettes/app.js logoHTML. */
export function Logo({ tenant, size = 34 }: { tenant: Brand; size?: number }) {
  if (tenant.logo_url)
    // eslint-disable-next-line @next/next/no-img-element -- served by the API, any size or SVG
    return <img src={tenant.logo_url} alt={tenant.app_name} width={size} height={size} style={{ objectFit: "contain" }} />;
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} role="img" aria-label={tenant.app_name}>
      <circle cx="50" cy="50" r="50" fill={tenant.color} />
      <text x="50" y="50" dy=".35em" textAnchor="middle" fontFamily="var(--font)" fontWeight={800}
        fontSize={tenant.mono.length > 1 ? 36 : 48} fill="#fff" letterSpacing={-1}>{tenant.mono}</text>
    </svg>
  );
}

export function SoonSymbol({ size = 34 }: { size?: number }) {
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} role="img" aria-label="Soon Sign">
      <path d="M68 31C61 22 36 22 36 37C36 51 64 48 64 63C64 79 37 79 30 69" fill="none" stroke="#1B2FB3" strokeWidth={9} strokeLinecap="round" />
      <circle cx="77" cy="74" r="5.5" fill="#6E3FA3" />
    </svg>
  );
}

/** Same monogram as an SVG data URL, for the favicon. */
export function monogramDataUrl(t: Pick<Brand, "color" | "mono">): string {
  const esc = (s: string) => s.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="${esc(t.color)}"/><text x="50" y="50" dy=".35em" text-anchor="middle" font-family="sans-serif" font-weight="800" font-size="${t.mono.length > 1 ? 36 : 48}" fill="#fff">${esc(t.mono)}</text></svg>`;
  return `data:image/svg+xml,${encodeURIComponent(svg)}`;
}
