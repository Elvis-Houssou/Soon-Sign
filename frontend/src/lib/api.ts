export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const NETWORK_ERROR = "Connexion impossible. Vérifiez votre réseau et réessayez.";

/** Non-JSON errors come from a proxy in front of the API (nginx 413, 502…): say what happened in French. */
const BY_STATUS: Record<number, string> = {
  413: "Fichier trop volumineux. Réduisez le nombre de pages ou la taille du fichier.",
  415: "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG.",
  502: NETWORK_ERROR, 503: NETWORK_ERROR, 504: NETWORK_ERROR,
};

function detailOf(body: unknown, status: number): string {
  const d = (body as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && typeof d[0]?.msg === "string") return d[0].msg;
  return BY_STATUS[status] ?? "Une erreur est survenue.";
}

/** Same-origin call to the API. Non-2xx → ApiError carrying the backend's French message. */
export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  const headers = new Headers(rest.headers);
  if (json !== undefined) headers.set("content-type", "application/json");
  let res: Response;
  try {
    res = await fetch(path, { ...rest, headers, credentials: "same-origin", body: json !== undefined ? JSON.stringify(json) : rest.body });
  } catch {
    throw new ApiError(0, NETWORK_ERROR);
  }
  const text = await res.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/") && !path.startsWith("/api/sign/") && !path.startsWith("/api/console/login")) {
      const here = location.pathname + location.search;
      location.assign(`/connexion?suite=${encodeURIComponent(here)}`);
    }
    throw new ApiError(res.status, detailOf(body, res.status));
  }
  return (res.status === 204 || !text ? undefined : body) as T;
}

/** Only same-site paths are accepted as a post-login destination. */
export function safeNext(raw: string | null): string {
  if (!raw?.startsWith("/")) return "/";
  // Parse like the router will (it drops tabs and newlines, reads "\" as "/"), then keep it only if still same-site.
  const base = "http://same.invalid";
  try {
    const u = new URL(raw, base);
    return u.origin === base ? u.pathname + u.search + u.hash : "/";
  } catch {
    return "/";
  }
}

export function messageOf(e: unknown): string {
  return e instanceof ApiError ? e.message : "Une erreur est survenue.";
}
