import { defineConfig } from "@playwright/test";

// Uses the Chrome that is already installed, so no browser has to be downloaded.
// Start the app with `npm run dev` first, or let Playwright start it.
export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    channel: "chrome",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: "npm --prefix .. run dev",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
