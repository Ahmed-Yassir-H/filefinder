import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { rememberToken } from "./api";
import { App } from "./App";
import { daysAgo } from "./dates";

type Answers = Record<string, () => Response>;

const idle = { stage: "idle", done: 0, total: 0, meaning: "ready", paused: false };
const folder = { id: 1, path: "/fake", problem: "", file_count: 2 };
const nothing = { all_words: false, used_meaning: true, hits: [] };
const hit = {
  file_id: 7,
  name: "1234.pdf",
  path: "/fake/1234.pdf",
  page: 2,
  modified_ms: new Date(2026, 2, 5, 12).getTime(),
  by_words: true,
  by_meaning: true,
  snippet: [
    { text: "Policy ", match: false },
    { text: "number", match: true },
  ],
};
const oneHit = { all_words: true, used_meaning: true, hits: [hit] };
const done = () => new Response(null, { status: 204 });

const normal: Answers = {
  "GET health": () => Response.json({ version: "9.9.9", can_browse: false, theme: "system", index_was_reset: false }),
  "GET folders": () => Response.json([folder]),
  "GET problems": () => Response.json([]),
  "GET progress": () => Response.json(idle),
  "GET answers": () => Response.json({ enabled: false, state: null }),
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

/** The bodies of all calls to one address. */
function sent(mock: ReturnType<typeof serve>, url: string): unknown[] {
  return mock.mock.calls
    .filter(([called]) => called === `/api/${url}`)
    .map(([, options]) => (options.body ? JSON.parse(options.body as string) : null) as unknown);
}

async function searchFor(text: string) {
  const box = await screen.findByLabelText("What are you looking for?");
  fireEvent.change(box, { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
}

async function openSettings() {
  fireEvent.click(await screen.findByRole("button", { name: "Folders and settings" }));
}

async function addMissingFolder() {
  await openSettings();
  fireEvent.change(screen.getByLabelText("Full folder path"), { target: { value: "/x" } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
}

function choose(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

let systemIsDark = false;
let systemThemeChanged: () => void = () => {};

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
  systemIsDark = false;
  vi.stubGlobal("matchMedia", () => ({
    get matches() {
      return systemIsDark;
    },
    addEventListener: (_: string, listener: () => void) => (systemThemeChanged = listener),
    removeEventListener: () => {},
  }));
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

test("says so when the server stops answering later", async () => {
  serve({ "GET progress": () => new Response(null, { status: 500 }) });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("stopped answering");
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

test("says when a damaged index had to be made again", async () => {
  serve({
    "GET health": () =>
      Response.json({ version: "1", can_browse: false, theme: "system", index_was_reset: true }),
  });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("add your folders again");
});

test("a new user is shown where to start", async () => {
  serve({ "GET folders": () => Response.json([]) });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Choose folders" }));
  expect(screen.getByRole("heading", { name: "Folders" })).toBeTruthy();
});

test("shows the file, page, date and matching words, and opens the file", async () => {
  const mock = serve({
    "POST search": () => Response.json(oneHit),
    "POST files/7/open": done,
  });
  render(<App />);
  await searchFor("number");
  expect(await screen.findByText("Found 1 file. Best match first.")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "1234.pdf" })).toBeTruthy();
  expect(screen.getByText("Page 2")).toBeTruthy();
  expect(screen.getByText("Matching words and meaning")).toBeTruthy();
  expect(screen.getByText(/^Changed .*2026/)).toBeTruthy();
  expect(screen.getByText("number").tagName).toBe("MARK");

  fireEvent.click(screen.getByRole("button", { name: "Open file 1234.pdf" }));
  await waitFor(() => expect(sent(mock, "files/7/open")).toHaveLength(1));
});

test("explains why a file could not be opened and keeps the results", async () => {
  serve({
    "POST search": () => Response.json(oneHit),
    "POST files/7/open": () => Response.json({ detail: "This file was moved." }, { status: 409 }),
  });
  render(<App />);
  await searchFor("number");
  fireEvent.click(await screen.findByRole("button", { name: "Open file 1234.pdf" }));
  expect((await screen.findByRole("alert")).textContent).toBe("This file was moved.");
  expect(screen.getByRole("heading", { name: "1234.pdf" })).toBeTruthy();
});

test("says when nothing was found", async () => {
  serve({ "POST search": () => Response.json(nothing) });
  render(<App />);
  await searchFor("unicorn");
  expect(await screen.findByText("I couldn't find it in your files.")).toBeTruthy();
});

test("changing filters repeats the last search, and they can be cleared", async () => {
  const mock = serve({
    "POST search": () => Response.json(nothing),
    "GET folders": () => Response.json([folder, { ...folder, id: 2, path: "/other" }]),
  });
  render(<App />);
  await screen.findByLabelText("Folder");
  choose("File type", ".pdf");
  expect(sent(mock, "search")).toEqual([]);

  await searchFor("unicorn");
  choose("Folder", "2");
  choose("Last changed", "7");
  choose("Find by", "keyword");
  await screen.findByText("I couldn't find it in your files. Try clearing the filters.");
  expect(sent(mock, "search").at(-1)).toEqual({
    text: "unicorn",
    mode: "keyword",
    extensions: [".pdf"],
    folder_id: 2,
    modified_from: daysAgo(7),
    modified_to: null,
  });

  fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(sent(mock, "search").at(-1)).toEqual({
    text: "unicorn",
    mode: "keyword",
    extensions: [],
    folder_id: null,
    modified_from: null,
    modified_to: null,
  });
});

test("dates can be chosen exactly", async () => {
  const mock = serve({ "POST search": () => Response.json(nothing) });
  render(<App />);
  await searchFor("unicorn");
  choose("Last changed", "custom");
  choose("From", "2026-01-02");
  choose("To", "2026-02-03");
  expect(sent(mock, "search").at(-1)).toMatchObject({
    modified_from: "2026-01-02",
    modified_to: "2026-02-03",
  });
});

test("days are counted across months and years", () => {
  expect(daysAgo(7, new Date(2027, 0, 3, 23, 59))).toBe("2026-12-27");
});

test("pause and resume", async () => {
  let paused = false;
  serve({
    "GET progress": () => Response.json({ ...idle, stage: "reading", done: 3, total: 9, paused }),
    "POST pause": () => {
      paused = true;
      return done();
    },
    "POST resume": () => {
      paused = false;
      return done();
    },
  });
  render(<App />);
  expect(await screen.findByText("Reading files: 3 of 9")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(await screen.findByText(/^Paused/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Resume" }));
  expect(await screen.findByText("Reading files: 3 of 9")).toBeTruthy();
});

test("says when finding by meaning is not available", async () => {
  serve({ "GET progress": () => Response.json({ ...idle, meaning: "not_installed" }) });
  render(<App />);
  expect(await screen.findByText(/its model is not installed/)).toBeTruthy();
});

test("a background update does not wipe an error message", async () => {
  const mock = serve({
    "GET progress": () => Response.json({ ...idle, stage: "reading", done: 1, total: 9 }),
    "POST folders": () => Response.json({ detail: "That folder was not found." }, { status: 400 }),
  });
  render(<App />);
  await addMissingFolder();
  await screen.findByRole("alert");

  const before = sent(mock, "problems").length;
  await vi.waitFor(() => expect(sent(mock, "problems").length).toBeGreaterThan(before + 1), 3000);
  expect(screen.getByRole("alert").textContent).toBe("That folder was not found.");
});

test("an old status that arrives late is ignored", async () => {
  const mock = serve({
    "POST folders": () => Response.json(null, { status: 201 }),
    "GET progress": () => Response.json({ ...idle, stage: "meanings", done: 1, total: 9 }),
  });
  const answer = mock.getMockImplementation()!;
  let first = true;
  let sendOldStatus = () => {};
  mock.mockImplementation((url, options) => {
    if (url !== "/api/progress" || !first) return answer(url, options);
    first = false;
    return new Promise((resolve) => {
      sendOldStatus = () => resolve(Response.json(idle));
    });
  });

  render(<App />);
  await openSettings();
  await vi.waitFor(() => expect(first).toBe(false));
  await addMissingFolder();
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

test("the chosen theme is used and saved, whatever the computer does", async () => {
  const mock = serve({ "PUT theme": done });
  render(<App />);
  await openSettings();
  const theme = () => document.documentElement.dataset.theme;
  expect(theme()).toBe("light");
  systemIsDark = true;
  systemThemeChanged();
  expect(theme()).toBe("dark");

  choose("Colours", "light");
  expect(theme()).toBe("light");
  systemThemeChanged();
  expect(theme()).toBe("light");
  expect(sent(mock, "theme")).toEqual([{ theme: "light" }]);
});

test("deleting app data asks first and forgets the last search", async () => {
  // jsdom does not show dialogs, so do the visible part here.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const mock = serve({ "POST search": () => Response.json(oneHit), "DELETE data": done });
  render(<App />);
  await searchFor("number");
  await screen.findByRole("heading", { name: "1234.pdf" });
  await openSettings();

  fireEvent.click(screen.getByRole("button", { name: "Delete all app data…" }));
  const dialog = await screen.findByRole("dialog");
  fireEvent.click(within(dialog).getByRole("button", { name: "Keep data" }));
  expect(sent(mock, "data")).toEqual([]);

  fireEvent.click(screen.getByRole("button", { name: "Delete all app data…" }));
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete app data" }));
  expect(await screen.findByText(/^All app data was deleted/)).toBeTruthy();
  expect(sent(mock, "data")).toHaveLength(1);
  expect(screen.queryByText("1234.pdf")).toBeNull();
});

const answersOn = { "GET answers": () => Response.json({ enabled: true, state: "ready" }) };
const statement = {
  text: "Your policy number is HL-1.",
  quote: "Policy number: HL-1",
  file_id: 7,
  name: "1234.pdf",
  page: 2,
};

test("answers are not offered while they are off or not ready", async () => {
  for (const settings of [
    { enabled: false, state: null },
    { enabled: true, state: "not_running" },
  ]) {
    serve({
      "POST search": () => Response.json(oneHit),
      "GET answers": () => Response.json(settings),
    });
    render(<App />);
    await searchFor("number");
    await screen.findByRole("heading", { name: "1234.pdf" });
    expect(screen.queryByRole("button", { name: "Write an AI answer" })).toBeNull();
    cleanup();
  }
});

test("shows an answer with its quote and source", async () => {
  const mock = serve({
    ...answersOn,
    "POST search": () => Response.json(oneHit),
    "POST answer": () => Response.json({ statements: [statement] }),
    "POST files/7/open": done,
  });
  render(<App />);
  await searchFor("number");
  fireEvent.click(await screen.findByRole("button", { name: "Write an AI answer" }));
  expect(await screen.findByText("Your policy number is HL-1.")).toBeTruthy();
  expect(screen.getByText("Policy number: HL-1").tagName).toBe("BLOCKQUOTE");
  expect(screen.getByText(/which can be wrong/)).toBeTruthy();
  expect(sent(mock, "answer")).toEqual(sent(mock, "search"));
  fireEvent.click(screen.getByRole("button", { name: "Open 1234.pdf, page 2" }));
  await waitFor(() => expect(sent(mock, "files/7/open")).toHaveLength(1));
});

test("does not show the same words twice", async () => {
  const copied = { ...statement, text: "Policy number: HL-1.", quote: "policy number HL-1" };
  serve({
    ...answersOn,
    "POST search": () => Response.json(oneHit),
    "POST answer": () => Response.json({ statements: [copied] }),
  });
  render(<App />);
  await searchFor("number");
  fireEvent.click(await screen.findByRole("button", { name: "Write an AI answer" }));
  await screen.findByText("Policy number: HL-1.");
  expect(document.querySelector("blockquote")).toBeNull();
});

test("says when there is no answer that can be proved", async () => {
  serve({
    ...answersOn,
    "POST search": () => Response.json(oneHit),
    "POST answer": () => Response.json({ statements: [] }),
  });
  render(<App />);
  await searchFor("number");
  fireEvent.click(await screen.findByRole("button", { name: "Write an AI answer" }));
  expect(await screen.findByText(/^I couldn't find it/)).toBeTruthy();
});

test("an answer can be stopped, and its late reply is ignored", async () => {
  const mock = serve({
    ...answersOn,
    "POST search": () => Response.json(oneHit),
  });
  const usual = mock.getMockImplementation()!;
  let reply = () => {};
  mock.mockImplementation((url, options) => {
    if (url !== "/api/answer") return usual(url, options);
    if (options.method === "DELETE") return Promise.resolve(done());
    return new Promise((resolve) => {
      reply = () => resolve(Response.json({ statements: [statement] }));
    });
  });
  render(<App />);
  await searchFor("number");
  fireEvent.click(await screen.findByRole("button", { name: "Write an AI answer" }));
  fireEvent.click(await screen.findByRole("button", { name: "Stop" }));
  expect(mock.mock.calls.some(([url, o]) => url === "/api/answer" && o.method === "DELETE")).toBe(
    true,
  );
  reply();
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(screen.queryByText(statement.text)).toBeNull();
  expect(screen.getByRole("button", { name: "Write an AI answer" })).toBeTruthy();
});

test("answers can be turned on, with help when Ollama is missing", async () => {
  let enabled = false;
  const mock = serve({
    "GET answers": () => Response.json({ enabled, state: enabled ? "not_running" : null }),
    "PUT answers": () => {
      enabled = true;
      return done();
    },
  });
  render(<App />);
  await openSettings();
  fireEvent.click(screen.getByLabelText("Offer AI answers"));
  expect(await screen.findByText(/^Ollama is not running/)).toBeTruthy();
  expect(sent(mock, "answers")).toContainEqual({ enabled: true });
});
