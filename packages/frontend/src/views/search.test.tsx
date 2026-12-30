import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Found } from "../api/types";
import { App } from "../App";
import { FakeServer, join, settle } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open() {
  render(<App />);
  await join();
}

function found(changes: Partial<Found> = {}): Found {
  return {
    projects: { hits: [], more: false },
    threads: { hits: [], more: false },
    ...changes,
  };
}

async function ask(words: string) {
  fireEvent.change(screen.getByRole("searchbox", { name: "Search" }), {
    target: { value: words },
  });
  await settle();
}

const asked = () => server.asked.filter((path) => path.startsWith("/api/search"));

test("the search opens from the bar and with the keys, and Escape closes it", async () => {
  await open();
  expect(screen.queryByRole("dialog")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /^Search/ }));
  expect(screen.getByRole("dialog", { name: "Search" })).toBeTruthy();
  fireEvent.keyDown(screen.getByRole("searchbox", { name: "Search" }), { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  // A K alone is a letter.
  fireEvent.keyDown(window, { key: "k" });
  expect(screen.queryByRole("dialog")).toBeNull();
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  expect(screen.getByRole("dialog", { name: "Search" })).toBeTruthy();
  fireEvent.keyDown(screen.getByRole("searchbox", { name: "Search" }), { key: "Escape" });
  fireEvent.keyDown(window, { key: "K", metaKey: true });
  expect(screen.getByRole("dialog", { name: "Search" })).toBeTruthy();
  // Nothing was asked for without a text.
  await ask("   ");
  expect(asked()).toEqual([]);
});

test("the search shows projects and threads in groups, the archived ones marked", async () => {
  server.gives.set(
    "/api/search?text=car+park",
    found({
      projects: {
        hits: [
          { id: "p", name: "parking", description: "Fees of a car park.", archived: false },
          { id: "old", name: "trial", description: "", archived: true },
        ],
        more: true,
      },
      threads: {
        hits: [
          {
            id: "t",
            title: "Receipt of the car park",
            state: "open",
            project_id: "p",
            project: "parking",
            archived: false,
          },
          {
            id: "u",
            title: "Car park at night",
            state: "closed",
            project_id: "p",
            project: "parking",
            archived: false,
          },
        ],
        more: false,
      },
    }),
  );
  await open();
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  await ask(" car park ");
  expect(asked()).toEqual(["/api/search?text=car+park"]);
  const dialog = within(screen.getByRole("dialog", { name: "Search" }));
  const projects = within(dialog.getByRole("region", { name: "Projects" }));
  expect(projects.getAllByRole("link").map((hit) => hit.textContent)).toEqual([
    "parkingFees of a car park.",
    "trialarchived",
  ]);
  expect(projects.getAllByRole("link")[0]?.getAttribute("href")).toBe("#/projects/p");
  expect(projects.getByText(/More fit/)).toBeTruthy();
  const threads = within(dialog.getByRole("region", { name: "Threads" }));
  expect(threads.getAllByRole("link").map((hit) => hit.textContent)).toEqual([
    "Receipt of the car parkparking",
    "Car park at nightparkingclosed",
  ]);
  expect(threads.queryByText(/More fit/)).toBeNull();

  // A hit opens its page and closes the search.
  fireEvent.click(threads.getAllByRole("link")[1] ?? document.body);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the search says when nothing fits", async () => {
  server.gives.set("/api/search?text=none", found());
  await open();
  fireEvent.click(screen.getByRole("button", { name: /^Search/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Search" }));
  expect(dialog.getByText(/finds names, titles and descriptions/)).toBeTruthy();
  expect(dialog.queryByText("Nothing fits.")).toBeNull();
  await ask("none");
  expect(dialog.getByText("Nothing fits.")).toBeTruthy();
  expect(dialog.queryByRole("region")).toBeNull();
});
