import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { rememberToken } from "./api";
import { App } from "./App";

type Answers = Record<string, () => Response>;

const normal: Answers = {
  "GET health": () => Response.json({ version: "9.9.9", can_browse: false }),
  "GET folders": () => Response.json([]),
  "GET problems": () => Response.json([]),
  "GET progress": () => Response.json({ stage: "idle", done: 0, total: 0, meaning: "ready" }),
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
  fireEvent.change(await screen.findByLabelText("What are you looking for?"), { target: { value: text } });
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
        used_meaning: true,
        hits: [
          {
            file_id: 1,
            name: "1234.pdf",
            path: "/fake/1234.pdf",
            page: 2,
            by_words: true,
            by_meaning: true,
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
  expect(await screen.findByText("Found 1 file. Best match first.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "1234.pdf" })).toBeTruthy();
  expect(screen.getByText("Page 2 · Matching words and meaning")).toBeTruthy();
  expect(screen.getByText("number").tagName).toBe("MARK");
});

test("says when nothing was found", async () => {
  serve({
    "POST search": () => Response.json({ all_words: false, used_meaning: true, hits: [] }),
  });
  render(<App />);
  await searchFor("unicorn");
  expect(await screen.findByText("I couldn't find it in your files.")).toBeTruthy();
});

test("sends the chosen way of searching", async () => {
  const mock = serve({
    "POST search": () => Response.json({ all_words: false, used_meaning: false, hits: [] }),
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText(/^Find by/), { target: { value: "keyword" } });
  await searchFor("unicorn");
  expect(await screen.findByText("No files contain those words.")).toBeTruthy();
  const sent = mock.mock.calls.find(([url]) => url === "/api/search")?.[1].body;
  expect(sent).toBe(JSON.stringify({ text: "unicorn", mode: "keyword" }));
});

test("says when finding by meaning is not available", async () => {
  serve({
    "GET progress": () =>
      Response.json({ stage: "idle", done: 0, total: 0, meaning: "not_installed" }),
  });
  render(<App />);
  expect(await screen.findByText(/its model is not installed/)).toBeTruthy();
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
    "GET progress": () => Response.json({ stage: "reading", done: 1, total: 9, meaning: "ready" }),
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

test("an old status that arrives late is ignored", async () => {
  const idle = { stage: "idle", done: 0, total: 0, meaning: "ready" };
  const busy = { stage: "meanings", done: 1, total: 9, meaning: "ready" };
  let added = false;
  let sendOldStatus = () => {};
  const mock = serve({
    "POST folders": () => {
      added = true;
      return Response.json(null, { status: 201 });
    },
    "GET progress": () => Response.json(busy),
    "GET folders": () =>
      Response.json(added ? [{ id: 1, path: "/fake", problem: "", file_count: 2 }] : []),
  });
  const answer = mock.getMockImplementation()!;
  let first = true;
  mock.mockImplementation((url, options) => {
    if (url !== "/api/progress" || !first) return answer(url, options);
    first = false;
    return new Promise((resolve) => {
      sendOldStatus = () => resolve(Response.json(idle));
    });
  });

  render(<App />);
  fireEvent.change(await screen.findByLabelText("Full folder path"), { target: { value: "/x" } });
  await vi.waitFor(() => expect(first).toBe(false));
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  await screen.findByText(/^Working out meanings/);
  sendOldStatus();
  await new Promise((resolve) => setTimeout(resolve, 100));
  expect(screen.queryByText("Up to date")).toBeNull();
  expect(screen.getByText(/^Working out meanings/)).toBeTruthy();
});

test("lists files that need attention", async () => {
  serve({
    "GET problems": () => Response.json([{ path: "/fake/locked.pdf", message: "Has a password." }]),
  });
  render(<App />);
  expect(await screen.findByText("1 file needs attention")).toBeTruthy();
  expect(screen.getByText("Has a password.", { exact: false })).toBeTruthy();
});
