import { forward } from "@/lib/backend";

// Dev / simple hosting only: in production the reverse proxy sends /api straight to uvicorn (evidence IP, plan R5).
const DROP = new Set(["host", "connection", "keep-alive", "transfer-encoding", "upgrade", "expect"]);

async function relay(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const headers: Record<string, string> = {};
  request.headers.forEach((v, k) => {
    if (!DROP.has(k) && !k.startsWith("x-middleware") && !k.startsWith("next-")) headers[k] = v;
  });
  let r;
  try {
    r = await forward({
      host: request.headers.get("host") ?? "", method: request.method, path: url.pathname + url.search, headers,
      body: request.method === "GET" || request.method === "HEAD" ? null : request.body,
    });
  } catch {
    return Response.json({ detail: "Le service est momentanément indisponible." }, { status: 502 });
  }
  const out = new Headers();
  for (const [k, v] of Object.entries(r.headers)) {
    if (k === "connection" || k === "transfer-encoding" || k === "keep-alive") continue;
    for (const one of Array.isArray(v) ? v : [v]) out.append(k, one);
  }
  const empty = r.status === 204 || r.status === 304 || request.method === "HEAD";
  if (empty) await r.body.cancel();
  return new Response(empty ? null : r.body, { status: r.status, headers: out });
}

export const GET = relay, POST = relay, PATCH = relay, PUT = relay, DELETE = relay, HEAD = relay;
