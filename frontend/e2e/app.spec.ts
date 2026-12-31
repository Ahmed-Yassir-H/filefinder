import { spawn } from "node:child_process";
import { once } from "node:events";
import path from "node:path";
import { createInterface } from "node:readline";
import { test as base, expect } from "@playwright/test";

const root = path.resolve(import.meta.dirname, "../..");
const python = path.join(
  root,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);

/** Starts the real app and gives each test its private address. */
const test = base.extend<object, { address: string }>({
  address: [
    // eslint-disable-next-line no-empty-pattern
    async ({}, use) => {
      const app = spawn(python, ["-m", "filefinder", "--no-window"], {
        cwd: root,
        env: { ...process.env, FILEFINDER_PORT: "0" },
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
      await use(address);
      app.kill();
      await exited;
    },
    { scope: "worker" },
  ],
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`opens and connects in ${colorScheme} mode`, async ({ page, address }) => {
    const outside: string[] = [];
    const problems: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).origin !== new URL(address).origin) outside.push(request.url());
    });
    page.on("console", (message) => {
      if (message.type() === "error") problems.push(message.text());
    });

    await page.emulateMedia({ colorScheme });
    await page.goto(address);

    await expect(page.getByRole("heading", { name: "FileFinder" })).toBeVisible();
    await expect(page.getByRole("status")).toContainText("Ready");
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      colorScheme === "light" ? "rgb(247, 248, 250)" : "rgb(20, 23, 29)",
    );
    expect(page.url()).not.toContain("token");
    expect(outside.filter((url) => !url.startsWith("data:"))).toEqual([]);
    expect(problems).toEqual([]);

    await page.reload();
    await expect(page.getByRole("status")).toContainText("Ready");
  });
}

test("a visitor without the token cannot connect", async ({ page, address }) => {
  await page.goto(new URL(address).origin);
  await expect(page.getByRole("status")).toContainText("could not connect");
});
