import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  workers: 1,
  globalSetup: "./e2e/global-setup.ts",
  // PW_CHANNEL=msedge (or chrome) uses an installed browser instead of `npx playwright install chromium`.
  use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL, trace: "retain-on-failure" },
  webServer: [
    { command: "python -m uv run uvicorn app.main:create_app --factory --port 8000", cwd: "../backend",
      url: "http://localhost:8000/api/health", reuseExistingServer: true, timeout: 120_000 },
    { command: "npm run dev", url: "http://localhost:3000", reuseExistingServer: true, timeout: 180_000 },
  ],
});
