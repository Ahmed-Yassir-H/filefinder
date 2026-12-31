import { expect, test } from "@playwright/test";

const DEMO = "http://127.0.0.1:4173/";

test("the demo answers its examples without contacting any other site", async ({ page }) => {
  const outside: string[] = [];
  const problems: string[] = [];
  page.on("request", (request) => {
    const { protocol, origin } = new URL(request.url());
    if (protocol !== "data:" && origin !== new URL(DEMO).origin) outside.push(request.url());
  });
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  await page.goto(DEMO);
  await expect(page.getByText("This is a demo.")).toBeVisible();

  const results = page.getByRole("region", { name: "Search" });
  const examples = page.getByRole("complementary").getByRole("button");
  for (const question of await examples.allInnerTexts()) {
    await page.getByRole("button", { name: question, exact: true }).click();
    await expect(page.getByLabel("What are you looking for?")).toHaveValue(question);
    await expect(results.getByRole("status").first()).toHaveText(/Found|couldn't find/);
    await expect(results.getByRole("alert")).toHaveCount(0);
  }

  await page.getByRole("button", { name: "is my vehicle protected?" }).click();
  await expect(results.getByRole("heading").first()).toHaveText("1234.pdf");
  await page.getByRole("button", { name: "Write an AI answer" }).click();
  await expect(page.getByRole("heading", { name: "AI answer" })).toBeVisible();

  const opened = page.waitForEvent("popup");
  await results.getByRole("button", { name: "Open file 1234.pdf" }).click();
  expect((await opened).url()).toBe(`${DEMO}files/1234.pdf`);
  expect(outside).toEqual([]);
  expect(problems).toEqual([]);
});

test("the demo is honest about what it cannot do", async ({ page }) => {
  await page.goto(DEMO);
  await page.getByLabel("What are you looking for?").fill("something else");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("knows only the example questions");

  await page.getByRole("button", { name: "Folders and settings" }).click();
  await page.getByLabel("Full folder path").fill("C:\\Users");
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByRole("alert")).toContainText("cannot read folders");
});
