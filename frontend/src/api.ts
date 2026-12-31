const TOKEN_KEY = "filefinder-token";

export interface Health {
  status: string;
  version: string;
}

/** Take the launch token out of the address, so it is no longer visible there. */
export function rememberToken(): void {
  const token = new URLSearchParams(window.location.hash.slice(1)).get("token");
  if (!token) return;
  sessionStorage.setItem(TOKEN_KEY, token);
  window.history.replaceState(null, "", window.location.pathname);
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch("/api/health", {
    headers: { "X-FileFinder-Token": sessionStorage.getItem(TOKEN_KEY) ?? "" },
    signal,
  });
  if (!response.ok) throw new Error(`The server answered with ${response.status}.`);
  return (await response.json()) as Health;
}
