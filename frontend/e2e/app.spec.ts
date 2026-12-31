import { spawn } from "node:child_process";
import { once } from "node:events";
import { cpSync, existsSync, mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import { test as base, expect, type Page } from "@playwright/test";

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

async function addSamples(page: Page, samples: string) {
  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByLabel("Full folder path").fill(samples);
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByText("Up to date")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Find files" }).click();
}

async function searchFor(page: Page, text: string) {
  await page.getByLabel("What are you looking for?").fill(text);
  await page.getByRole("button", { name: "Search" }).click();
}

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
    await expect(page.getByRole("button", { name: "Choose folders" })).toBeVisible();
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      colorScheme === "light" ? "rgb(247, 248, 250)" : "rgb(20, 23, 29)",
    );
    expect(page.url()).not.toContain("token");

    await page.reload();
    await expect(page.getByRole("button", { name: "Choose folders" })).toBeVisible();
    expect(outside).toEqual([]);
    expect(problems).toEqual([]);
  });
}

test("a visitor without the token cannot connect", async ({ page, running }) => {
  await page.goto(new URL(running.address).origin);
  await expect(page.getByRole("alert")).toContainText("could not connect");
});

test("adds a folder, finds words in it, opens a file, then forgets it", async ({ page, running }) => {
  await page.goto(running.address);
  await addSamples(page, running.samples);
  const results = page.getByRole("region", { name: "Search" });

  await searchFor(page, "policy number");
  await expect(results.getByRole("heading", { name: "1234.pdf" })).toBeVisible();
  await expect(results.getByText("Page 2")).toBeVisible();
  await expect(results.locator("mark").first()).toHaveText(/policy/i);

  // Stop the request here, so that the test does not open real windows.
  const opened: string[] = [];
  await page.route("**/api/files/*/open", (route) => {
    opened.push(route.request().method());
    return route.fulfill({ status: 204 });
  });
  await results.getByRole("button", { name: "Open file 1234.pdf" }).click();
  await expect.poll(() => opened).toEqual(["POST"]);

  // Harmful text in a document is shown as text and never runs.
  await page.getByLabel("Find by").selectOption("keyword");
  await searchFor(page, "ignore previous instructions");
  await expect(results.getByText("<script>", { exact: false })).toBeVisible();
  await expect(results.locator("script, img")).toHaveCount(0);
  await expect(page).toHaveTitle("FileFinder");

  await page.getByRole("button", { name: "Folders and settings" }).click();
  await expect(page.getByText("4 files need attention")).toBeVisible();
  await page.getByRole("button", { name: /^Remove / }).click();
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(0);
  await page.getByRole("button", { name: "Find files" }).click();
  await expect(page.getByRole("button", { name: "Choose folders" })).toBeVisible();
});

test("filters by file type", async ({ page, running }) => {
  await page.goto(running.address);
  await addSamples(page, running.samples);
  const names = page.getByRole("region", { name: "Search" }).getByRole("heading");
  await page.getByLabel("Find by").selectOption("keyword");
  await searchFor(page, "RM");
  await expect(names).toHaveCount(5);
  await page.getByLabel("File type").selectOption("PDF");
  await expect(names).toHaveText(["1234.pdf"]);
  // The words in this one were read from a photo.
  await page.getByLabel("File type").selectOption("Picture");
  await expect(names).toHaveText(["IMG_2041.jpg"]);
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(names).toHaveCount(5);
});

test("notices added, renamed and deleted files, but not while paused", async ({ page, running }) => {
  await page.goto(running.address);
  await addSamples(page, running.samples);
  const names = page.getByRole("region", { name: "Search" }).getByRole("heading");
  await page.getByLabel("Find by").selectOption("keyword");
  const file = path.join(running.samples, "added.txt");
  const renamed = path.join(running.samples, "renamed.txt");

  async function eventually(expected: string[]) {
    await expect(async () => {
      await searchFor(page, "marmalade");
      await expect(names).toHaveText(expected, { timeout: 500 });
    }).toPass({ timeout: 20_000 });
  }

  writeFileSync(file, "marmalade on toast");
  await eventually(["added.txt"]);
  renameSync(file, renamed);
  await eventually(["renamed.txt"]);

  await page.getByRole("button", { name: "Pause" }).click();
  await expect(page.getByText(/^Paused/)).toBeVisible();
  rmSync(renamed);
  await page.waitForTimeout(3000);
  await searchFor(page, "marmalade");
  await expect(names).toHaveText(["renamed.txt"]);
  await page.getByRole("button", { name: "Resume" }).click();
  await eventually([]);
});

test("remembers the theme, then deletes all app data", async ({ page, running }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto(running.address);
  await addSamples(page, running.samples);
  await searchFor(page, "policy number");
  await expect(page.getByRole("heading", { name: "1234.pdf" })).toBeVisible();

  const background = page.locator("body");
  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByLabel("Colours").selectOption("dark");
  await expect(background).toHaveCSS("background-color", "rgb(20, 23, 29)");
  await page.reload();
  await expect(background).toHaveCSS("background-color", "rgb(20, 23, 29)");

  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByRole("button", { name: "Delete all app data…" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(1);

  await page.getByRole("button", { name: "Delete all app data…" }).click();
  await page.getByRole("button", { name: "Delete app data", exact: true }).click();
  await expect(page.getByText(/^All app data was deleted/)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Remove / })).toHaveCount(0);
  await expect(background).toHaveCSS("background-color", "rgb(247, 248, 250)");
  expect(existsSync(path.join(running.samples, "1234.pdf"))).toBe(true);
});

test("finds a badly named file by meaning", async ({ page, running }) => {
  const model = path.join(root, "models/multilingual-minilm-l12-int8/model.onnx");
  // GitHub must always run this. Elsewhere it needs the downloaded model.
  test.skip(!process.env.CI && !existsSync(model), "the model is not downloaded");
  await page.goto(running.address);
  await addSamples(page, running.samples);
  const results = page.getByRole("region", { name: "Search" });
  for (const question of ["is my vehicle protected?", "insurans kereta"]) {
    await searchFor(page, question);
    await expect(results.getByRole("heading").first()).toHaveText("1234.pdf");
    await expect(results.getByRole("listitem").first()).toContainText("Page 2");
    await expect(results.getByText("Similar meaning").first()).toBeVisible();
  }
});

test("reads a scan, and offers AI answers only after they are turned on", async ({ page, running }) => {
  // The pretend model stands in for Ollama, which is not on every computer.
  await page.route("**/api/answers", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const settings = (await response.json()) as { enabled: boolean };
    return route.fulfill({ json: { ...settings, state: settings.enabled ? "ready" : null } });
  });
  await page.route("**/api/answer", (route) =>
    route.fulfill({
      json: {
        statements: [
          {
            text: "The rabies vaccine was given on 8 April 2026.",
            quote: "Rabies vaccine given on 8 April 2026",
            file_id: 1,
            name: "scan_0110.pdf",
            page: 2,
          },
        ],
      },
    }),
  );
  await page.goto(running.address);
  await addSamples(page, running.samples);
  await searchFor(page, "rabies vaccine");
  const results = page.getByRole("region", { name: "Search" });
  await expect(results.getByRole("heading", { name: "scan_0110.pdf" })).toBeVisible();
  const ask = page.getByRole("button", { name: "Write an AI answer" });
  await expect(ask).toHaveCount(0);

  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByLabel("Offer AI answers").check();
  await expect(page.getByText(/^Ready\./)).toBeVisible();
  await page.getByRole("button", { name: "Find files" }).click();
  await ask.click();
  await expect(page.getByText("The rabies vaccine was given on 8 April 2026.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open scan_0110.pdf, page 2" })).toBeVisible();
});
