import { defineConfig } from "@playwright/test";

// Use the browser already on the computer, so no extra browser is downloaded.
const channel = process.platform === "win32" ? "msedge" : "chrome";

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: Boolean(process.env.CI),
  timeout: 30_000,
  use: { channel },
});
