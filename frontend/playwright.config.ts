import { defineConfig } from "@playwright/test";

// Use the browser already on the computer, so no extra browser is downloaded.
const channel = process.platform === "win32" ? "msedge" : "chrome";

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: Boolean(process.env.CI),
  timeout: 60_000,
  // Each test starts its own app with its own data, so two can run at once.
  fullyParallel: true,
  workers: 2,
  use: { channel },
  // Only the demo site needs this. The app tests start the real app instead.
  webServer: {
    command: "npx vite preview --config vite.demo.config.ts",
    url: "http://127.0.0.1:4173/",
    reuseExistingServer: false,
  },
});
