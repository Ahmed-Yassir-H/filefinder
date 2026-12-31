const TOKEN_KEY = "filefinder-token";

export interface Health {
  version: string;
  can_browse: boolean;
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
}

export interface Problem {
  path: string;
  message: string;
}

export interface Hit {
  file_id: number;
  name: string;
  path: string;
  page: number | null;
  snippet: { text: string; match: boolean }[];
  by_words: boolean;
  by_meaning: boolean;
}

export interface SearchResults {
  hits: Hit[];
  all_words: boolean;
  used_meaning: boolean;
}

export type Mode = "combined" | "keyword" | "meaning";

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
export const getFolders = () => call<Folder[]>("GET", "folders");
export const addFolder = (path: string) => call<undefined>("POST", "folders", { path });
export const pickFolder = () => call<{ path: string | null }>("POST", "folders/pick");
export const removeFolder = (id: number) => call<undefined>("DELETE", `folders/${id}`);
export const startScan = () => call<undefined>("POST", "scan");
export const getProgress = () => call<Progress>("GET", "progress");
export const getProblems = () => call<Problem[]>("GET", "problems");
export const search = (text: string, mode: Mode) =>
  call<SearchResults>("POST", "search", { text, mode });
