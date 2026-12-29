import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import {
  FakeServer,
  aProject,
  aQuestion,
  aRun,
  join,
  settle,
  tell,
} from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";
import { isSamePage, pageOf } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
  localStorage.clear();
  delete document.documentElement.dataset.colours;
});

async function open(address = "") {
  window.location.hash = address;
  render(<App />);
  await join();
}

function bar() {
  return within(screen.getByRole("navigation", { name: "Pages" }));
}

function page() {
  return within(screen.getByRole("main"));
}

test("each address leads to one page", () => {
  expect(pageOf("#/runs/a-1")).toEqual({ name: "run", id: "a-1" });
  expect(pageOf("#/threads/a")).toEqual({ name: "thread", id: "a" });
  expect(pageOf("#/projects/a")).toEqual({ name: "console", id: "a" });
  expect(pageOf("#/projects/a/threads")).toEqual({ name: "threads", id: "a" });
  expect(pageOf("#/projects/a/settings")).toEqual({ name: "settings", id: "a" });
  expect(pageOf("#/overview")).toEqual({ name: "overview" });
  expect(pageOf("#/waiting")).toEqual({ name: "waiting" });
  const wrong = ["#/other", "#/runs/a/b", "#/waiting/a", "#/runs/<a>", "#/threads"];
  for (const address of [...wrong, "#/projects/a/other", "#/threads/a/settings"]) {
    expect(pageOf(address)).toEqual({ name: "unknown" });
  }
  expect(pageOf("")).toEqual({ name: "overview" });
  expect(pageOf("#/")).toEqual({ name: "overview" });
});

test("an address of before the rework still leads to its page", () => {
  expect(pageOf("#/projects")).toEqual({ name: "overview" });
  expect(pageOf("#/consoles/a")).toEqual({ name: "console", id: "a" });
  expect(isSamePage("#/consoles/a", "#/projects/a")).toBe(true);
  expect(isSamePage("#/projects/a", "#/projects/b")).toBe(false);
  expect(isSamePage("#/projects/a", "#/projects/a/threads")).toBe(false);
  expect(isSamePage("#/other", "#/other")).toBe(false);
});

test("the bar shows the projects, what works and the count of what waits", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { state: "running", thread: "Count cars", project: "parking" }),
    aRun("b", { state: "running" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("b")]);
  await open();
  const links = bar()
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
  expect(links).toEqual([
    ["Waiting for you1", "#/waiting"],
    ["Projects", "#/overview"],
    ["parking", "#/projects/parking/threads"],
    ["Runs without a project", "#/runs"],
    ["runningCount cars, parking", "#/runs/a"],
    ["askstask b", "#/runs/b"],
  ]);

  server.gives.set("/api/runs?at_work=true", []);
  server.gives.set("/api/waiting", []);
  server.gives.set("/api/projects", [aProject("parking"), aProject("trains")]);
  await tell({ what: "run" });
  await tell({ what: "waiting" });
  await tell({ what: "project" });
  expect(bar().getByText("trains")).toBeTruthy();
  expect(bar().queryByText("Working now")).toBeNull();
  expect(bar().getByText("Waiting for you").textContent).toBe("Waiting for you");
});

test("the tab of the browser counts what waits for a person", async () => {
  server.gives.set("/api/waiting", [aQuestion("a"), aQuestion("b")]);
  await open();
  expect(document.title).toBe("(2) agent-xt");
  server.gives.set("/api/waiting", []);
  await tell({ what: "waiting" });
  expect(document.title).toBe("agent-xt");
});

test("the bar marks the page that is open, also after a reload", async () => {
  await open("#/runs");
  expect(bar().getByText("Runs without a project").getAttribute("aria-current")).toBe(
    "page",
  );
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe(
    "Runs without a project",
  );
});

test("a lost connection is shown and the lists stay", async () => {
  server.gives.set("/api/runs?alone=true", [aRun("a", { state: "finished" })]);
  await open("#/runs");
  expect(screen.getByRole("status").textContent).toBe("connected");
  const link = page().getByRole("link");
  expect(link.getAttribute("href")).toBe("#/runs/a");
  expect(link.textContent).toContain("task afinished");
  act(() => {
    FakeSocket.to("/api/live/changes").end(1006);
  });
  expect(screen.getByRole("status").textContent).toBe("not connected");
  expect(page().getByRole("link")).toBe(link);
});

test("an address without a page is said", async () => {
  await open("#/other");
  expect(page().getByRole("alert").textContent).toContain("no page");
});

test("a run of a thread names the way to it", async () => {
  server.gives.set(
    "/api/runs/a",
    aRun("a", {
      thread_id: "t",
      place: 2,
      thread: "Count cars",
      project_id: "p",
      project: "parking",
    }),
  );
  await open("#/runs/a");
  const path = screen.getByRole("navigation", { name: "Path" });
  expect(path.textContent).toBe("Projects / parking / Count cars / Run 2");
  const ways = within(path)
    .getAllByRole("link")
    .map((link) => link.getAttribute("href"));
  expect(ways).toEqual(["#/overview", "#/projects/p", "#/threads/t"]);
});

test("the choice of the colours is kept in the browser", async () => {
  await open();
  const choice = screen.getByLabelText<HTMLSelectElement>("Colours");
  expect(choice.value).toBe("system");
  fireEvent.change(choice, { target: { value: "dark" } });
  expect(document.documentElement.dataset.colours).toBe("dark");
  cleanup();
  render(<App />);
  expect(screen.getByLabelText<HTMLSelectElement>("Colours").value).toBe("dark");
  fireEvent.change(screen.getByLabelText("Colours"), { target: { value: "system" } });
  expect(document.documentElement.dataset.colours).toBeUndefined();
});

function start(task: string): HTMLButtonElement {
  fireEvent.change(screen.getByLabelText("Task"), { target: { value: task } });
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Start a run" });
  fireEvent.click(button);
  return button;
}

test("a run is started with the task and its page opens", async () => {
  await open("#/runs");
  expect(start(" ").disabled).toBe(true);
  expect(server.sent).toEqual([]);
  server.answers.set("/api/runs", { status: 201, body: aRun("new") });
  expect(start("Read it.").disabled).toBe(true);
  await settle();
  expect(server.sent).toEqual([
    { method: "POST", path: "/api/runs", body: { task: "Read it." } },
  ]);
  expect(window.location.hash).toBe("#/runs/new");
});

test("a run that cannot be started is said and the task stays", async () => {
  await open("#/runs");
  server.answers.set("/api/runs", { status: 500 });
  const button = start("Read it.");
  await settle();
  expect(screen.getByRole("alert").textContent).toContain("could not be started");
  expect(screen.getByLabelText<HTMLTextAreaElement>("Task").value).toBe("Read it.");
  expect(button.disabled).toBe(false);
});
