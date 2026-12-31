import { NextResponse, type NextRequest } from "next/server";
import { hostKind } from "@/lib/host";

const PREFIX = { console: "/console", tenant: "/t", site: "/site" } as const;

/** Sorts each page request by host into /console, /t or /site; public URLs never show the prefix. */
export function proxy(request: NextRequest) {
  const kind = hostKind(request.headers.get("host") ?? "", process.env.SS_PLATFORM_DOMAIN ?? "soonsign.com").kind;
  const url = request.nextUrl.clone();
  url.pathname = PREFIX[kind] + (url.pathname === "/" ? "" : url.pathname);
  // The public path, for the login redirect of server layouts (they cannot read the URL otherwise).
  const headers = new Headers(request.headers);
  headers.set("x-ss-path", request.nextUrl.pathname + request.nextUrl.search);
  return NextResponse.rewrite(url, { request: { headers } });
}

// /api is excluded so uploads are streamed by the route handler, never buffered (and truncated) by the proxy.
export const config = { matcher: ["/((?!api/|_next/|favicon.ico|.*\\.[a-z0-9]+$).*)"] };
