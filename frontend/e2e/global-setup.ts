import { execFileSync } from "node:child_process";

/** Seeds a fresh tenant + admin; workers inherit the credentials through process.env. */
export default function globalSetup() {
  const out = execFileSync("python", ["-m", "uv", "run", "--project", "../backend", "python", "e2e/seed.py"], { encoding: "utf8" });
  const seed = JSON.parse(out.trim().split("\n").pop()!);
  process.env.E2E_SLUG = seed.slug;
  process.env.E2E_EMAIL = seed.email;
  process.env.E2E_PASSWORD = seed.password;
}
