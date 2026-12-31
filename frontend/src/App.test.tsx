import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { rememberToken } from "./api";
import { App } from "./App";

type Answers = Record<string, () => Response>;

const normal: Answers = {
  "GET health": () => Response.json({ version: "9.9.9", can_browse: false }),
  "GET folders": () => Response.json([]),
  "GET problems": () => Response.json([]),
  "GET progress": () => Response.json({ scanning: false, done: 0, total: 0 }),
};

/** A pretend server. Returns the calls it receives. */
function serve(answers: Answers = {}) {
  const all = { ...normal, ...answers };
  const mock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>((url, options) => {
    const answer = all[`${options.method} ${url.replace("/api/", "")}`];
    return Promise.resolve(answer ? answer() : new Response(null, { status: 404 }));
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

async function searchFor(text: string) {
  fireEvent.change(await screen.findByLabelText("Words to find"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
}

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("explains what to do when the server refuses", async () => {
  serve({ "GET health": () => new Response(null, { status: 401 }) });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("open the app again");
});

test("sends the launch token and removes it from the address", async () => {
  const mock = serve();
  window.history.replaceState(null, "", "/#token=abc-123");
  rememberToken();
  expect(window.location.hash).toBe("");

  render(<App />);
  await screen.findByText("Version 9.9.9");
  expect(mock.mock.calls[0]?.[1].headers).toMatchObject({ "X-FileFinder-Token": "abc-123" });
});

test("shows the file, page and matching words", async () => {
  serve({
    "POST search": () =>
      Response.json({
        all_words: true,
        hits: [
          {
            file_id: 1,
            name: "1234.pdf",
            path: "/fake/1234.pdf",
            page: 2,
            snippet: [
              { text: "Policy ", match: false },
              { text: "number", match: true },
            ],
          },
        ],
      }),
  });
  render(<App />);
  await searchFor("number");
  expect(await screen.findByText("Found 1 file.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "1234.pdf" })).toBeTruthy();
  expect(screen.getByText("Page 2")).toBeTruthy();
  expect(screen.getByText("number").tagName).toBe("MARK");
});

test("says when nothing was found", async () => {
  serve({ "POST search": () => Response.json({ all_words: true, hits: [] }) });
  render(<App />);
  await searchFor("unicorn");
  expect(await screen.findByText("No files contain those words.")).toBeTruthy();
});

test("shows why a folder was refused", async () => {
  serve({
    "POST folders": () => Response.json({ detail: "That folder was not found." }, { status: 400 }),
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Full folder path"), { target: { value: "/x" } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  expect((await screen.findByRole("alert")).textContent).toBe("That folder was not found.");
});

test("a background update does not wipe an error message", async () => {
  const mock = serve({
    "GET progress": () => Response.json({ scanning: true, done: 1, total: 9 }),
    "POST folders": () => Response.json({ detail: "That folder was not found." }, { status: 400 }),
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Full folder path"), { target: { value: "/x" } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  await screen.findByRole("alert");

  const updates = () => mock.mock.calls.filter(([url]) => url === "/api/problems").length;
  const before = updates();
  await vi.waitFor(() => expect(updates()).toBeGreaterThan(before + 1), 3000);
  expect(screen.getByRole("alert").textContent).toBe("That folder was not found.");
});

test("lists files that need attention", async () => {
  serve({
    "GET problems": () => Response.json([{ path: "/fake/locked.pdf", message: "Has a password." }]),
  });
  render(<App />);
  expect(await screen.findByText("1 file needs attention")).toBeTruthy();
  expect(screen.getByText("Has a password.", { exact: false })).toBeTruthy();
});
