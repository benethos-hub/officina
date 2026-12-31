import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { ShownOnce } from "./ShownOnce";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(clipboard?: { writeText: (text: string) => Promise<void> }) {
  vi.stubGlobal("navigator", { clipboard });
  render(<ShownOnce what="the password">maple orbit seven</ShownOnce>);
}

async function copy() {
  fireEvent.click(screen.getByRole("button", { name: "Copy the password" }));
  await act(() => Promise.resolve());
}

test("a value that is shown once takes the focus, so that nobody misses it", () => {
  show();
  expect(document.activeElement).toBe(screen.getByRole("group", { name: "the password" }));
});

test("a value that is shown once is copied, and the block says so", async () => {
  const writeText = vi.fn(() => Promise.resolve());
  show({ writeText });
  expect(screen.getByText("maple orbit seven").tagName).toBe("CODE");
  expect(screen.getByRole("status").textContent).toBe("");
  await copy();
  expect(writeText.mock.calls).toEqual([["maple orbit seven"]]);
  expect(screen.getByRole("status").textContent).toBe("Copied.");
});

test("nobody takes a value for copied that the browser did not copy", async () => {
  const byHand = "The browser did not copy it. Mark it and copy it by hand.";
  show({ writeText: () => Promise.reject(new Error("not allowed")) });
  await copy();
  expect(screen.getByRole("status").textContent).toBe(byHand);

  // Without a safe connection the browser has no clipboard at all.
  cleanup();
  show();
  await copy();
  expect(screen.getByRole("status").textContent).toBe(byHand);
});

test("a value that was shown once is nowhere when its block is gone", async () => {
  const logged = (["log", "info", "warn", "error", "debug"] as const).map((way) =>
    vi.spyOn(console, way),
  );
  show({ writeText: () => Promise.reject(new Error("not allowed")) });
  const { href } = window.location;
  await copy();
  cleanup();
  expect(document.documentElement.outerHTML).not.toContain("maple");
  expect(localStorage).toHaveLength(0);
  expect(sessionStorage).toHaveLength(0);
  expect(window.location.href).toBe(href);
  for (const way of logged) expect(way).not.toHaveBeenCalled();
  vi.restoreAllMocks();
});
