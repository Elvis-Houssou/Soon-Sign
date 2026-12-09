// @vitest-environment node
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import http from "node:http";
import type { AddressInfo } from "node:net";
import { forward } from "./backend";

let server: http.Server;
beforeAll(async () => {
  server = http.createServer((req, res) => {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      res.statusCode = 201;
      res.setHeader("set-cookie", ["a=1; Path=/", "b=2; Path=/"]);
      res.setHeader("content-type", "application/json");
      res.end(JSON.stringify({ method: req.method, url: req.url, host: req.headers.host, cookie: req.headers.cookie, body }));
    });
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  process.env.SS_API_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});
afterAll(() => server.close());

describe("forward", () => {
  it("garde l'hôte, les cookies et le corps, et rend tous les set-cookie", async () => {
    const r = await forward({
      host: "lesmetis.localhost:3000", method: "POST", path: "/api/x?y=1",
      headers: { cookie: "ss_session=abc", "content-type": "application/json" }, body: '{"a":1}',
    });
    expect(r.status).toBe(201);
    expect(r.headers["set-cookie"]).toEqual(["a=1; Path=/", "b=2; Path=/"]);
    const echo = JSON.parse(await new Response(r.body).text());
    expect(echo).toEqual({ method: "POST", url: "/api/x?y=1", host: "lesmetis.localhost:3000", cookie: "ss_session=abc", body: '{"a":1}' });
  });
});
