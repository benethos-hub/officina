import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Found } from "../api/types";
import { App } from "../App";
import { FakeServer, aChatPage, aProject, join, settle } from "../live/fakeServer";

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
    chats: { hits: [], more: false },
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

test("the search shows the chats whose titles fit in a group of their own", async () => {
  server.gives.set("/api/chats", aChatPage([]));
  const chats = { hits: [{ id: "c1", title: "Which libraries write a table file?" }], more: true };
  server.gives.set("/api/search?text=table", { ...found(), chats });
  await open();
  fireEvent.click(screen.getByRole("button", { name: /^Search/ }));
  const field = screen.getByRole<HTMLInputElement>("searchbox", { name: "Search" });
  expect(field.placeholder).toBe("Find a project, a thread or a chat");
  await ask("table");
  const window = within(screen.getByRole("dialog", { name: "Search" }));
  const group = within(window.getByRole("region", { name: "Chats" }));
  const hit = group.getByRole("link", { name: /Which libraries/ });
  expect(hit.getAttribute("href")).toBe("#/chats/c1");
  expect(group.getByText("More fit. A longer text narrows them.")).toBeTruthy();
  expect(screen.queryByText("Nothing fits.")).toBeNull();
});

/** Two projects of one name. The second one is in the archive and belongs to another user. */
function giveTwoOfOneName() {
  const own = aProject("cars", { owner: { id: "reader", name: "Reader" } });
  const other = aProject("cars-of-bo", {
    name: "cars",
    owner: { id: "u2", name: "Bo" },
    archived_at: "2026-01-03T03:04:05Z",
  });
  server.gives.set("/api/projects", [own]);
  server.gives.set("/api/projects?archived=true", [own, other]);
}

test("the search says whose a project is, also beside a thread", async () => {
  giveTwoOfOneName();
  const hit = { name: "cars", description: "", archived: false };
  const thread = { title: "Count cars", state: "open", project: "cars", archived: false } as const;
  const answer = found({
    projects: { hits: [{ id: "cars", ...hit }, { id: "cars-of-bo", ...hit }], more: false },
    threads: {
      hits: [
        { id: "t", project_id: "cars", ...thread },
        { id: "u", project_id: "cars-of-bo", ...thread },
      ],
      more: false,
    },
  });
  server.gives.set("/api/search?text=cars", answer);
  await open();
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  await ask("cars");
  const dialog = within(screen.getByRole("dialog", { name: "Search" }));
  const hits = (title: string) =>
    within(dialog.getByRole("region", { name: title }))
      .getAllByRole("link")
      .map((one) => one.textContent);
  expect(hits("Projects")).toEqual(["cars", "cars, of Bo"]);
  expect(hits("Threads")).toEqual(["Count carscars", "Count carscars, of Bo"]);
});
