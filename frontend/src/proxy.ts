import { NextResponse, type NextRequest } from "next/server";
import { hostKind } from "@/lib/host";

const PREFIX = { console: "/console", tenant: "/t", site: "/site" } as const;

/** Sorts each page request by host into /console, /t or /site; public URLs never show the prefix. */
export function proxy(request: NextRequest) {
  const kind = hostKind(request.headers.get("host") ?? "", process.env.SS_PLATFORM_DOMAIN ?? "soonsign.ci").kind;
  const url = request.nextUrl.clone();
  url.pathname = PREFIX[kind] + (url.pathname === "/" ? "" : url.pathname);
  return NextResponse.rewrite(url);
}

// /api is excluded so uploads are streamed by the route handler, never buffered (and truncated) by the proxy.
export const config = { matcher: ["/((?!api/|_next/|favicon.ico|.*\.[a-z0-9]+$).*)"] };
