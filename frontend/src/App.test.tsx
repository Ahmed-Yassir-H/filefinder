import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { rememberToken } from "./api";
import { App } from "./App";

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the version when the server is ready", async () => {
  const fetchMock = vi.fn(() => Promise.resolve(Response.json({ status: "ok", version: "9.9.9" })));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  expect(await screen.findByText("Ready. Version 9.9.9")).toBeTruthy();
});

test("explains what to do when the server refuses", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(null, { status: 401 }))));
  render(<App />);
  expect(await screen.findByText(/open the app again/)).toBeTruthy();
});

test("sends the launch token and removes it from the address", async () => {
  const fetchMock = vi.fn<(url: string, options: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(Response.json({ status: "ok", version: "1" })),
  );
  vi.stubGlobal("fetch", fetchMock);
  window.history.replaceState(null, "", "/#token=abc-123");

  rememberToken();
  expect(window.location.hash).toBe("");

  render(<App />);
  await screen.findByText("Ready. Version 1");
  expect(fetchMock.mock.calls[0]?.[1].headers).toEqual({ "X-FileFinder-Token": "abc-123" });
});
