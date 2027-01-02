import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aProject, aQuestion, aRun, aWaitingPause, join } from "../live/fakeServer";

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
  window.location.hash = "#/working";
  render(<App />);
  await join();
}

function page() {
  return within(screen.getByRole("main"));
}

function rows() {
  return page()
    .queryAllByRole("link")
    .map((row) => [
      row.getAttribute("href"),
      row.querySelector(".what")?.textContent,
      row.querySelector(".mark")?.textContent,
    ]);
}

test("no run is at work", async () => {
  await open();
  expect(page().getByText("No run is at work.")).toBeTruthy();
  expect(page().queryByRole("group", { name: "State" })).toBeNull();
});

test("the runs at work are listed with their thread, their project and their state", async () => {
  const ofThread = { thread_id: "t", thread: "Count cars", place: 2 };
  const inChat = { thread_id: "talk", thread: "Fees", place: 1, project_id: null, project: null };
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { ...ofThread, state: "running", project_id: "parking", project: "parking" }),
    aRun("b", { state: "running" }),
    aRun("c", { ...inChat, state: "running" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("b")]);
  await open();
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("Working now");
  expect(rows()).toEqual([
    ["#/runs/a", "Count cars, run 2parking", "running"],
    ["#/runs/b", "thread fees, run 1parking", "asks"],
    // A thread without a project is a chat.
    ["#/runs/c", "Fees, run 1A chat", "running"],
  ]);
  const bar = within(screen.getByRole("navigation", { name: "Pages" }));
  const entry = bar.getByRole("link", { name: "Working now 3" });
  expect(entry.getAttribute("aria-current")).toBe("page");

  const states = within(page().getByRole("group", { name: "State" }));
  expect(states.getAllByRole("button").map((button) => button.textContent)).toEqual([
    "All 3",
    "Running 2",
    "Waiting for you 1",
  ]);
  fireEvent.click(states.getByRole("button", { name: "Waiting for you 1" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/b"]);
  fireEvent.click(states.getByRole("button", { name: "Running 2" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/a", "#/runs/c"]);
});

test("a run with an agent that is paused until a person acts is told from the others", async () => {
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { state: "running" }),
    aRun("b", { state: "running" }),
  ]);
  server.gives.set("/api/waiting/pauses", [aWaitingPause("b")]);
  await open();
  expect(rows().map(([, , mark]) => mark)).toEqual(["running", "paused"]);
  fireEvent.click(page().getByRole("button", { name: "Waiting for you 1" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/b"]);
});

test("many runs at work come in parts", async () => {
  const some = (count: number) =>
    Array.from({ length: count }, (_, at) => aRun(`r${String(at + 1)}`, { state: "running" }));
  server.gives.set("/api/runs?at_work=true", some(45));
  server.gives.set("/api/waiting", [aQuestion("r30")]);
  await open();
  const rest = () =>
    page().queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  expect(rows()).toHaveLength(20);
  expect(rest()).toBe("20 of 45Show more");
  fireEvent.click(page().getByRole("button", { name: "Show more" }));
  expect(rows()).toHaveLength(40);
  // A filter counts all runs, also those that do not stand there yet.
  fireEvent.click(page().getByRole("button", { name: "Waiting for you 1" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/r30"]);
  expect(rest()).toBeUndefined();
  fireEvent.click(page().getByRole("button", { name: "All 45" }));
  expect(rest()).toBe("20 of 45Show more");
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

test("a run says whose its project is when it is not the own one", async () => {
  giveTwoOfOneName();
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { state: "running", project_id: "cars", project: "cars" }),
    aRun("b", { state: "running", project_id: "cars-of-bo", project: "cars" }),
  ]);
  await open();
  expect(rows().map(([, what]) => what)).toEqual([
    "thread fees, run 1cars",
    "thread fees, run 1cars, of Bo",
  ]);
});
