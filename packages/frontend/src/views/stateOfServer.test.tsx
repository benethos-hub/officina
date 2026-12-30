import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { StateOfServer, WorkerSeen } from "../api/ahead";
import { App } from "../App";
import { FakeServer, join } from "../live/fakeServer";
import { ALL_SETTINGS } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/settings", { writing_rules: "", answer_language: "" });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

function aWorker(id: string, changes: Partial<WorkerSeen> = {}): WorkerSeen {
  return {
    id,
    can: ["commands", "repository"],
    models: ["default"],
    first_seen_at: "2026-01-02T03:00:00Z",
    last_seen_at: "2026-01-02T03:04:05Z",
    ...changes,
  };
}

async function open(changes: Partial<StateOfServer> = {}) {
  const state: StateOfServer = {
    started_at: "2026-01-02T02:00:00Z",
    database_revision: "0047",
    newest_revision: "0047",
    nats_answers: true,
    tasks_waiting: 0,
    tasks_at_work: 1,
    workers: [aWorker("a1")],
    missing: [],
    ...changes,
  };
  server.gives.set("/api/state", state);
  window.location.hash = ALL_SETTINGS;
  render(<App />);
  await join();
}

function part(title: string) {
  return within(within(screen.getByRole("main")).getByRole("region", { name: title }));
}

function facts() {
  return [...(part("Server").getByText("Database").closest("dl")?.querySelectorAll("dd") ?? [])].map(
    (fact) => fact.textContent,
  );
}

test("a server of an earlier version says nothing of itself", async () => {
  window.location.hash = ALL_SETTINGS;
  render(<App />);
  await join();
  const page = within(screen.getByRole("main"));
  expect(page.getByRole("heading", { name: "Writing rules" })).toBeTruthy();
  expect(page.queryByRole("heading", { name: "Workers" })).toBeNull();
  expect(page.queryByRole("heading", { name: "Server" })).toBeNull();
});

test("the page lists the workers with what each can do and its models", async () => {
  await open({
    workers: [
      aWorker("a1", { can: ["search", "commands", "folder"], models: ["default", "sonnet"] }),
      aWorker("b2", { can: [], models: [] }),
    ],
  });
  const rows = within(part("Workers").getByRole("list", { name: "Workers" })).getAllByRole(
    "listitem",
  );
  expect(rows.map((row) => row.querySelector(".what")?.textContent)).toEqual([
    "Worker a1It searches the web, runs commands and has a folder for the folders that projects name.Models default and sonnet.",
    "Worker b2It runs agents that need none of the things below.It names no model.",
  ]);
  expect(rows[0]?.querySelector("time")?.getAttribute("datetime")).toBe("2026-01-02T03:04:05Z");
  expect(part("Workers").queryByRole("note")).toBeNull();
  expect(part("Workers").getByText(/A worker gives a sign every 30 seconds/)).toBeTruthy();
});

test("the page names what no worker can do and who needs it", async () => {
  await open({
    missing: [
      { ability: "search", name: null, types: ["web-researcher"], projects: [] },
      { ability: "model", name: "opus", types: ["coordinator", "adviser"], projects: [] },
      {
        ability: "disk",
        name: null,
        types: [],
        projects: [
          { id: "p1", name: "invoice-export" },
          { id: "p2", name: "parking" },
        ],
      },
      { ability: "folder", name: "plans", types: [], projects: [{ id: "p2", name: "parking" }] },
      { ability: "repository", name: "Parking", types: [], projects: [] },
    ],
  });
  const lacks = within(part("Workers").getByRole("note", { name: "What no worker can do" }));
  expect([...lacks.getAllByText(/^No worker/)].map((one) => one.textContent)).toEqual([
    "No worker searches the web. It is needed by the type web-researcher.",
    "No worker has the model opus. It is needed by the types coordinator and adviser.",
    "No worker reaches the files of projects on a disk. It is needed by the project invoice-export and the project parking.",
    "No worker has the folder plans. It is needed by the project parking.",
    "No worker has the repository Parking.",
  ]);
  expect(lacks.getAllByRole("link", { name: "parking" })[0]?.getAttribute("href")).toBe(
    "#/projects/p2",
  );
});

test("without a worker the page says so and how many tasks wait", async () => {
  await open({
    workers: [],
    tasks_waiting: 2,
    missing: [{ ability: "commands", name: null, types: ["engineer"], projects: [] }],
  });
  expect(part("Workers").getByRole("status").textContent).toBe(
    "No worker is there. 2 tasks wait for one. They begin when a worker is started.",
  );
  // Everything is missing then. The page does not list it.
  expect(part("Workers").queryByRole("note")).toBeNull();
  expect(part("Workers").queryByRole("list")).toBeNull();
});

test("right after a start the page does not say what is missing", async () => {
  await open({ missing: null });
  expect(part("Workers").getByText(/The server started a moment ago/)).toBeTruthy();
});

test("the page says how the database, the messaging and the tasks stand", async () => {
  await open({ tasks_waiting: 3 });
  expect(facts().slice(0, 3)).toEqual([
    "current Its tables have the revision that this server needs, 0047.",
    "answers It carries the tasks to the workers.",
    "3 wait for a worker, 1 is at work",
  ]);
  expect(part("Server").getByText("Started").nextElementSibling?.querySelector("time")).toBeTruthy();
});

test("the page says when the database lags and when the messaging is silent", async () => {
  await open({
    database_revision: "0046",
    nats_answers: false,
    tasks_waiting: null,
    tasks_at_work: null,
  });
  expect(facts().slice(0, 3)).toEqual([
    "not current Its tables have the revision 0046. This server needs 0047.",
    "does not answer No task reaches a worker, and nothing comes back from one.",
    "not known while NATS does not answer",
  ]);
});
