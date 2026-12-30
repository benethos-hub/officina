import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aQuestion, aRun, join } from "../live/fakeServer";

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
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { ...ofThread, state: "running", project_id: "parking", project: "parking" }),
    aRun("b", { state: "running" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("b")]);
  await open();
  expect(page().getByRole("heading", { level: 1 }).textContent).toBe("Working now");
  expect(rows()).toEqual([
    ["#/runs/a", "Count cars, run 2parking", "running"],
    ["#/runs/b", "task bWithout a project", "asks"],
  ]);
  const bar = within(screen.getByRole("navigation", { name: "Pages" }));
  const entry = bar.getByRole("link", { name: "Working now 2" });
  expect(entry.getAttribute("aria-current")).toBe("page");

  const states = within(page().getByRole("group", { name: "State" }));
  expect(states.getAllByRole("button").map((button) => button.textContent)).toEqual([
    "All 2",
    "Running 1",
    "Asks 1",
  ]);
  fireEvent.click(states.getByRole("button", { name: "Asks 1" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/b"]);
  fireEvent.click(states.getByRole("button", { name: "Running 1" }));
  expect(rows().map(([address]) => address)).toEqual(["#/runs/a"]);
});
