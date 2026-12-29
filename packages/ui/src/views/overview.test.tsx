import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import { FakeServer, aProject, aQuestion, aRun, join, tell } from "../live/fakeServer";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

async function open(address = "") {
  window.location.hash = address;
  render(<App />);
  await join();
}

function part(name: string) {
  return within(within(screen.getByRole("main")).getByRole("region", { name }));
}

function names(of: { getAllByRole: (role: string) => HTMLElement[] }, role: string) {
  return of.getAllByRole(role).map((one) => one.textContent);
}

test("the overview is the first page and is empty at first", async () => {
  await open();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Overview");
  expect(part("Waiting for you").getByText("Nothing waits for you.")).toBeTruthy();
  expect(part("Projects").getByText("There is no project yet.")).toBeTruthy();
  expect(part("Projects").queryByRole("group", { name: "State" })).toBeNull();
  // Nobody started a run without a project.
  expect(screen.queryByRole("region", { name: "Runs without a project" })).toBeNull();
});

test("what waits is answered on the overview, and a link leads to the rest", async () => {
  server.gives.set("/api/waiting", ["a", "b", "c", "d"].map((id) => aQuestion(id)));
  await open();
  const waiting = part("Waiting for you");
  expect(waiting.getByRole("heading", { level: 2 }).textContent).toBe("Waiting for you 4");
  expect(waiting.getAllByRole("article")).toHaveLength(3);
  expect(waiting.getAllByLabelText("Answer")).toHaveLength(3);
  const all = waiting.getByRole("link", { name: "Show all 4" });
  expect(all.getAttribute("href")).toBe("#/waiting");
  server.gives.set("/api/waiting", [aQuestion("d")]);
  await tell({ what: "waiting" });
  expect(waiting.getAllByRole("article")).toHaveLength(1);
  expect(waiting.queryByRole("link", { name: /Show all/ })).toBeNull();
});

test("the filters narrow the projects by their state and their name", async () => {
  server.gives.set("/api/projects", ["parking", "trains", "planes"].map((id) => aProject(id)));
  server.gives.set("/api/runs?at_work=true", [
    aRun("a", { project_id: "parking" }),
    aRun("b", { project_id: "trains" }),
  ]);
  server.gives.set("/api/waiting", [aQuestion("a", { project_id: "parking" })]);
  await open();
  const projects = part("Projects");
  const states = within(projects.getByRole("group", { name: "State" }));
  expect(names(states, "button")).toEqual([
    "All 3",
    "Needs you 1",
    "Working 2",
    "At rest 1",
  ]);
  expect(names(projects, "link")).toEqual([
    "parkingneeds you1 waits for you, 1 works",
    "trainsworking1 works",
    "planesat restWithout a repository",
  ]);
  fireEvent.click(states.getByRole("button", { name: "Working 2" }));
  expect(names(projects, "heading")).toEqual(["Projects", "parking", "trains"]);
  fireEvent.change(projects.getByLabelText("Find a project"), { target: { value: "TRA" } });
  expect(names(projects, "heading")).toEqual(["Projects", "trains"]);
  fireEvent.click(states.getByRole("button", { name: "At rest 1" }));
  expect(projects.getByText("No project fits.")).toBeTruthy();
});

test("the newest runs without a project stand on the overview", async () => {
  const runs = ["a", "b", "c", "d"].map((id) => aRun(id, { state: "finished" }));
  server.gives.set("/api/runs?alone=true", runs);
  await open();
  const alone = part("Runs without a project");
  const rows = within(alone.getByRole("list")).getAllByRole("link");
  expect(rows.map((row) => row.getAttribute("href"))).toEqual([
    "#/runs/a",
    "#/runs/b",
    "#/runs/c",
  ]);
  expect(rows[0]?.textContent).toContain("task afinished");
  expect(alone.getByRole("link", { name: "All runs" }).getAttribute("href")).toBe("#/runs");
});

test("the address of a new project opens the form, and the button closes it", async () => {
  await open("#/overview/new");
  const button = screen.getByRole("button", { name: "New project" });
  expect(button.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByLabelText("Name")).toBeTruthy();
  fireEvent.click(button);
  expect(screen.queryByLabelText("Name")).toBeNull();
  // The address no longer names the form, so the way back does not open it again.
  expect(window.location.hash).toBe("#/overview");
  fireEvent.click(button);
  expect(screen.getByLabelText("Name")).toBeTruthy();
});

test("the overview shows the archived projects under a filter of their own", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  server.gives.set("/api/projects?archived=true", [
    aProject("parking"),
    aProject("trial", { archived_at: "2026-01-03T03:04:05Z" }),
  ]);
  await open();
  const projects = part("Projects");
  expect(projects.getAllByRole("link").map((tile) => tile.textContent)).toEqual([
    "parkingat restWithout a repository",
  ]);
  expect(projects.getByRole("button", { name: /^All/ }).textContent).toBe("All 1");
  fireEvent.click(projects.getByRole("button", { name: "Archived 1" }));
  const [trial] = projects.getAllByRole("link");
  expect(trial?.className).toBe("card tile quiet");
  expect(trial?.getAttribute("href")).toBe("#/projects/trial");
  expect(trial?.textContent).toContain("trialarchivedIn the archive since");
});

test("the overview has no filter for the archive when nothing is archived", async () => {
  server.gives.set("/api/projects", [aProject("parking")]);
  // A server of an earlier version knows no archive and lists every project.
  server.gives.set("/api/projects?archived=true", [aProject("parking")]);
  await open();
  const projects = part("Projects");
  expect(projects.queryByRole("button", { name: /^Archived/ })).toBeNull();
  expect(projects.getAllByRole("link")).toHaveLength(1);
});
