const TOKEN_KEY = "filefinder-token";

export type Theme = "system" | "light" | "dark";
export type Mode = "combined" | "keyword" | "meaning";

export interface Health {
  version: string;
  can_browse: boolean;
  theme: Theme;
  /** The saved index was damaged, so an empty one was made. */
  index_was_reset: boolean;
}

export interface Folder {
  id: number;
  path: string;
  problem: string;
  file_count: number;
}

export interface Progress {
  stage: "idle" | "reading" | "meanings";
  done: number;
  total: number;
  meaning: "ready" | "not_installed" | "failed";
  paused: boolean;
}

export interface Problem {
  path: string;
  message: string;
}

export interface Query {
  text: string;
  mode: Mode;
  extensions: string[];
  folder_id: number | null;
  /** Dates such as 2026-12-31. Both days are included. */
  modified_from: string | null;
  modified_to: string | null;
}

export interface Hit {
  file_id: number;
  name: string;
  path: string;
  page: number | null;
  modified_ms: number;
  snippet: { text: string; match: boolean }[];
  by_words: boolean;
  by_meaning: boolean;
}

export interface SearchResults {
  hits: Hit[];
  all_words: boolean;
  used_meaning: boolean;
}

export interface AnswerSettings {
  enabled: boolean;
  /** Not checked while answers are off. */
  state: "ready" | "not_running" | "no_model" | null;
}

export interface Statement {
  text: string;
  quote: string;
  file_id: number;
  name: string;
  page: number | null;
}

/** Take the launch token out of the address, so it is no longer visible there. */
export function rememberToken(): void {
  const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
  if (!token) return;
  sessionStorage.setItem(TOKEN_KEY, token);
  window.history.replaceState(null, "", window.location.pathname);
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {
    "X-FileFinder-Token": sessionStorage.getItem(TOKEN_KEY) ?? "",
  };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(`/api/${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  const data: unknown = text ? JSON.parse(text) : undefined;
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | undefined)?.detail;
    throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again.");
  }
  return data as T;
}

export const getHealth = () => call<Health>("GET", "health");
export const setTheme = (theme: Theme) => call<undefined>("PUT", "theme", { theme });
export const getFolders = () => call<Folder[]>("GET", "folders");
export const addFolder = (path: string) => call<undefined>("POST", "folders", { path });
export const pickFolder = () => call<{ path: string | null }>("POST", "folders/pick");
export const removeFolder = (id: number) => call<undefined>("DELETE", `folders/${id}`);
export const startScan = () => call<undefined>("POST", "scan");
export const pause = () => call<undefined>("POST", "pause");
export const resume = () => call<undefined>("POST", "resume");
export const getProgress = () => call<Progress>("GET", "progress");
export const getProblems = () => call<Problem[]>("GET", "problems");
export const search = (query: Query) => call<SearchResults>("POST", "search", query);
export const openFile = (id: number) => call<undefined>("POST", `files/${id}/open`);
export const deleteAllData = () => call<undefined>("DELETE", "data");
export const getAnswerSettings = () => call<AnswerSettings>("GET", "answers");
export const setAnswers = (enabled: boolean) => call<undefined>("PUT", "answers", { enabled });
export const askForAnswer = (query: Query) =>
  call<{ statements: Statement[] }>("POST", "answer", query);
export const stopAnswer = () => call<undefined>("DELETE", "answer");
