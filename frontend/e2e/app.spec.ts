import { spawn } from "node:child_process";
import { once } from "node:events";
import { cpSync, existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import { test as base, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const python = path.join(
  root,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);

interface RunningApp {
  address: string;
  samples: string;
}

/** Starts the real app with an empty index and its own copy of the fake files. */
const test = base.extend<{ running: RunningApp }>({
  // eslint-disable-next-line no-empty-pattern
  running: async ({}, use) => {
    const folder = mkdtempSync(path.join(tmpdir(), "filefinder-e2e-"));
    const samples = path.join(folder, "samples");
    cpSync(path.join(root, "samples"), samples, { recursive: true });
    const app = spawn(python, ["-m", "filefinder", "--no-window"], {
      cwd: root,
      env: { ...process.env, FILEFINDER_PORT: "0", FILEFINDER_DATA_DIR: path.join(folder, "data") },
      stdio: ["ignore", "pipe", "inherit"],
    });
    const exited = once(app, "exit");
    const firstLine = once(createInterface({ input: app.stdout }), "line");
    const address = await Promise.race([
      firstLine.then(([line]) => String(line)),
      exited.then(() => {
        throw new Error("FileFinder stopped before it was ready.");
      }),
    ]);
    await use({ address, samples });
    app.kill();
    await exited;
    rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  },
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`opens in ${colorScheme} mode without contacting the internet`, async ({ page, running }) => {
    const outside: string[] = [];
    const problems: string[] = [];
    page.on("request", (request) => {
      const { origin, protocol } = new URL(request.url());
      if (protocol !== "data:" && origin !== new URL(running.address).origin) {
        outside.push(request.url());
      }
    });
    page.on("console", (message) => {
      if (message.type() === "error") problems.push(message.text());
    });

    await page.emulateMedia({ colorScheme });
    await page.goto(running.address);
    await expect(page.getByLabel("What are you looking for?")).toBeVisible();
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      colorScheme === "light" ? "rgb(247, 248, 250)" : "rgb(20, 23, 29)",
    );
    expect(page.url()).not.toContain("token");

    await page.reload();
    await expect(page.getByLabel("What are you looking for?")).toBeVisible();
    expect(outside).toEqual([]);
    expect(problems).toEqual([]);
  });
}

test("a visitor without the token cannot connect", async ({ page, running }) => {
  await page.goto(new URL(running.address).origin);
  await expect(page.getByRole("alert")).toContainText("could not connect");
});

test("adds a folder, finds words in it, then forgets it", async ({ page, running }) => {
  await page.goto(running.address);
  const results = page.getByRole("region", { name: "Search" });

  async function searchFor(text: string) {
    await page.getByLabel("What are you looking for?").fill(text);
    await page.getByRole("button", { name: "Search" }).click();
  }

  await page.getByLabel("Full folder path").fill(running.samples);
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByText("Up to date")).toBeVisible();
  await expect(page.getByText("4 files need attention")).toBeVisible();

  await searchFor("policy number");
  await expect(results.getByRole("heading", { name: "1234.pdf" })).toBeVisible();
  await expect(results.getByText("Page 2")).toBeVisible();
  await expect(results.locator("mark").first()).toHaveText(/policy/i);

  // Harmful text in a document is shown as text and never runs.
  await page.getByLabel(/^Find by/).selectOption("keyword");
  await searchFor("ignore previous instructions");
  await expect(results.getByText("<script>", { exact: false })).toBeVisible();
  await expect(results.locator("script, img")).toHaveCount(0);
  await expect(page).toHaveTitle("FileFinder");

  await page.getByRole("button", { name: /^Remove / }).click();
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(0);
  await searchFor("policy number");
  await expect(results.getByText("No files contain those words.")).toBeVisible();
});

test("finds a badly named file by meaning", async ({ page, running }) => {
  const model = path.join(root, "models/multilingual-minilm-l12-int8/model.onnx");
  // GitHub must always run this. Elsewhere it needs the downloaded model.
  test.skip(!process.env.CI && !existsSync(model), "the model is not downloaded");
  await page.goto(running.address);
  const results = page.getByRole("region", { name: "Search" });
  await page.getByLabel("Full folder path").fill(running.samples);
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByText("Up to date")).toBeVisible();

  for (const question of ["is my vehicle protected?", "insurans kereta"]) {
    await page.getByLabel("What are you looking for?").fill(question);
    await page.getByRole("button", { name: "Search" }).click();
    await expect(results.getByRole("heading").first()).toHaveText("1234.pdf");
    await expect(results.getByText("Page 2 · Similar meaning")).toBeVisible();
  }
});
