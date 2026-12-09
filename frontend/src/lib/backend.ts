import "server-only";
import http from "node:http";
import { Readable } from "node:stream";

export type Forwarded = { status: number; headers: Record<string, string | string[]>; body: ReadableStream<Uint8Array> };

/** Calls FastAPI with the caller's Host (the backend picks the tenant from it). node:http, because fetch may rewrite Host. */
export function forward(opts: {
  host: string;
  method: string;
  path: string;
  headers: Record<string, string>;
  body?: ReadableStream<Uint8Array> | Buffer | string | null;
}): Promise<Forwarded> {
  const base = new URL(process.env.SS_API_URL ?? "http://127.0.0.1:8000");
  return new Promise((resolve, reject) => {
    const req = http.request(
      { hostname: base.hostname, port: base.port, method: opts.method, path: opts.path, headers: { ...opts.headers, host: opts.host } },
      (res) => {
        const headers: Record<string, string | string[]> = {};
        for (const [k, v] of Object.entries(res.headers)) if (v !== undefined) headers[k] = v;
        resolve({ status: res.statusCode ?? 502, headers, body: Readable.toWeb(res) as ReadableStream<Uint8Array> });
      },
    );
    req.on("error", reject);
    const b = opts.body;
    if (b == null) req.end();
    else if (typeof b === "string" || Buffer.isBuffer(b)) req.end(b);
    else Readable.fromWeb(b as import("node:stream/web").ReadableStream).on("error", reject).pipe(req);
  });
}
