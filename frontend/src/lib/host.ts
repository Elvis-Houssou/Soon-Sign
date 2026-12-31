/** A tenant without slug came by its own address (signe.client.com): the backend knows whose it is. */
export type HostKind = { kind: "console" } | { kind: "tenant"; slug?: string } | { kind: "site" };

// Same rules as backend/app/tenancy.py::_slug_from_host.
const RESERVED = new Set(["app", "api", "console", "www", "mail", "admin"]);

export function hostKind(host: string, platformDomain: string): HostKind {
  const h = host.replace(/:\d+$/, "").toLowerCase();
  if (h === `console.${platformDomain}` || h === "console.localhost") return { kind: "console" };
  for (const suffix of [`.${platformDomain}`, ".localhost"]) {
    if (!h.endsWith(suffix)) continue;
    const slug = h.slice(0, -suffix.length);
    if (slug && !slug.includes(".") && !RESERVED.has(slug)) return { kind: "tenant", slug };
  }
  const ours = [platformDomain, "localhost"].some((d) => h === d || h.endsWith(`.${d}`));
  return ours || !h.includes(".") || /^[\d.]+$/.test(h) ? { kind: "site" } : { kind: "tenant" };
}
