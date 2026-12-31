/**
 * Stands in for the app's local server, inside the web page.
 *
 * The real interface runs unchanged on top of this. Search results and answers
 * were worked out earlier by the real app, with scripts/make_demo.py.
 */

import type { AnswerSettings, Folder, Health, Hit, Query, SearchResults, Theme } from "../src/api";
import saved from "./data.json";

type SavedHit = Omit<Hit, "modified_ms"> & { days_old: number };
type SavedSearch = Omit<SearchResults, "hits"> & { hits: SavedHit[] };

export const questions = saved.questions;
const searches = saved.searches as Record<string, Record<Query["mode"], SavedSearch>>;
const answers = saved.answers as Record<string, unknown>;

const DAY_MS = 24 * 60 * 60 * 1000;
const FOLDER: Folder = {
  id: 1,
  path: "Sample files",
  problem: "",
  file_count: saved.file_count,
};
const UNKNOWN =
  "This demo knows only the example questions above. The real app answers any question about your own files.";
const NOT_IN_DEMO = "This demo cannot read folders on your computer. The real app can.";

let theme: Theme = "system";
let paused = false;
let answersOn = true;
const names = new Map<number, string>();

function refuse(detail: string): Response {
  return Response.json({ detail }, { status: 400 });
}

const done = () => new Response(null, { status: 204 });

function known(query: Query): string | undefined {
  const text = query.text.trim().toLowerCase();
  return questions.find((question) => question.toLowerCase() === text);
}

function search(query: Query): Response {
  const question = known(query);
  const found = question && searches[question]?.[query.mode];
  if (!found) return refuse(UNKNOWN);
  const today = Date.now();
  const hits = found.hits
    .map(({ days_old, ...hit }) => ({ ...hit, modified_ms: today - days_old * DAY_MS }))
    .filter(({ name, modified_ms }) => {
      const type = name.slice(name.lastIndexOf(".")).toLowerCase();
      const from = query.modified_from ? Date.parse(`${query.modified_from}T00:00`) : -Infinity;
      const to = query.modified_to ? Date.parse(`${query.modified_to}T23:59:59`) : Infinity;
      return (
        (query.extensions.length === 0 || query.extensions.includes(type)) &&
        modified_ms >= from &&
        modified_ms <= to
      );
    });
  for (const hit of hits) names.set(hit.file_id, hit.path);
  return Response.json({ ...found, hits });
}

function openSample(id: number): Response {
  const path = names.get(id);
  if (!path) return refuse("This file is not part of the demo.");
  const parts = path.split("/").slice(1).map(encodeURIComponent);
  window.open(`./files/${parts.join("/")}`, "_blank", "noopener");
  return done();
}

function reply(method: string, path: string, body: unknown): Response {
  const health: Health = { version: "demo", can_browse: false, theme, index_was_reset: false };
  const settings: AnswerSettings = { enabled: answersOn, state: answersOn ? "ready" : null };
  switch (`${method} ${path}`) {
    case "GET health":
      return Response.json(health);
    case "GET folders":
      return Response.json([FOLDER]);
    case "GET problems":
      return Response.json(saved.problems);
    case "GET progress":
      return Response.json({ stage: "idle", done: 0, total: 0, meaning: "ready", paused });
    case "GET answers":
      return Response.json(settings);
    case "PUT answers":
      answersOn = (body as { enabled: boolean }).enabled;
      return done();
    case "PUT theme":
      theme = (body as { theme: Theme }).theme;
      return done();
    case "POST pause":
    case "POST resume":
      paused = path === "pause";
      return done();
    case "POST scan":
    case "DELETE answer":
      return done();
    case "POST search":
      return search(body as Query);
    case "POST answer": {
      const question = known(body as Query);
      return question ? Response.json(answers[question]) : refuse(UNKNOWN);
    }
  }
  const file = /^files\/(\d+)\/open$/.exec(path);
  return file ? openSample(Number(file[1])) : refuse(NOT_IN_DEMO);
}

/** Answers the interface's requests here. Nothing is sent anywhere. */
export function startDemoServer(): void {
  window.fetch = (input, options) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const body: unknown =
      typeof options?.body === "string" ? JSON.parse(options.body) : undefined;
    return Promise.resolve(reply(options?.method ?? "GET", url.replace(/^\/api\//, ""), body));
  };
}
