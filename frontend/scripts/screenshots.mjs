// Takes the README pictures from the demo site, so they only show fake files.
// Usage, in the frontend folder: npm run build, then: node scripts/screenshots.mjs

import path from "node:path";
import { chromium } from "@playwright/test";
import { preview } from "vite";

const here = path.resolve(import.meta.dirname, "..");
const pictures = path.join(here, "../docs/images");
const server = await preview({ configFile: path.join(here, "vite.demo.config.ts") });
const channel = process.platform === "win32" ? "msedge" : "chrome";
const browser = await chromium.launch({ channel });

async function take(name, colorScheme, prepare) {
  const page = await browser.newPage({ viewport: { width: 1000, height: 900 }, colorScheme });
  await page.goto("http://127.0.0.1:4173/");
  await prepare(page);
  // Move away, so that no button looks as if it is being pointed at.
  await page.mouse.move(0, 0);
  await page.locator("#root").screenshot({ path: path.join(pictures, name) });
  await page.close();
}

await take("search.png", "light", async (page) => {
  await page.getByRole("button", { name: "is my vehicle protected?" }).click();
  await page.getByRole("button", { name: /^Open file/ }).waitFor();
});
await take("answer-dark.png", "dark", async (page) => {
  await page.getByRole("button", { name: "when is my cat's next rabies vaccine due?" }).click();
  await page.getByRole("button", { name: "Write an AI answer" }).click();
  await page.getByRole("heading", { name: "AI answer" }).waitFor();
});
await take("settings.png", "light", async (page) => {
  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByText("Up to date").waitFor();
});

await browser.close();
await server.close();
console.log(`Saved the pictures in ${pictures}`);
