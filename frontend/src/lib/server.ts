import "server-only";
import { headers } from "next/headers";
import { forward } from "./backend";
import type { Me, Tenant } from "./types";

/** GET a backend JSON route as the current visitor (same Host, same cookies). */
export async function backendJson<T>(path: string): Promise<{ status: number; data: T | null }> {
  const h = await headers();
  const r = await forward({
    host: h.get("host") ?? "", method: "GET", path,
    headers: { cookie: h.get("cookie") ?? "", accept: "application/json" },
  });
  const text = await new Response(r.body).text();
  const ok = r.status >= 200 && r.status < 300;
  return { status: r.status, data: ok && text ? (JSON.parse(text) as T) : null };
}

export async function getTenant(): Promise<Tenant | null> {
  return (await backendJson<Tenant>("/api/tenant")).data;
}

export async function getMe(): Promise<Me | null> {
  return (await backendJson<Me>("/api/auth/me")).data;
}
