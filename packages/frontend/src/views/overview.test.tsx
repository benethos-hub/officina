import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "../App";
import {
  FakeServer,
  aPoint,
  aPointQuestion,
  aProjectInList,
  aProjectList,
  aQuestion,
  aRun,
  join,
  settle,
  tell,
} from "../live/fakeServer";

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

const LIST = "/api/overview/projects";

test("the points of a thread are one thing that waits, on the tile as in the bar", async () => {
  const points = [7, 8].map((id) => ({ ...aPoint(id, { state: "offered" }), entries: [] }));
  server.gives.set("/api/waiting/points", [aPointQuestion(points)]);
  // The server counts each point.
  const project = aProjectInList("parking", { standing: "needs_person", points_waiting: 2 });
  server.gives.set(LIST, aProjectList([project]));
  await open();
  const waiting = part("Waiting for you");
  expect(waiting.getByRole("heading", { level: 2 }).textContent).toBe("Waiting for you 1");
  expect(waiting.getByRole("article", { name: "Points for the memory" })).toBeTruthy();
  const tile = part("Projects").getByRole("link");
  expect(tile.textContent).toBe("parkingneeds you1 waits for you");
});

test("a tile shows how its project stands, as the server says it", async () => {
  const counts = { every: 4, needs_person: 1, working: 2, at_rest: 1, archived: 0 };
  const projects = [
    aProjectInList("parking", {
      description: "Lots.",
      standing: "needs_person",
      questions_waiting: 1,
      commands_waiting: 1,
      runs_working: 1,
    }),
    aProjectInList("trains", { standing: "working", runs_working: 2, threads_outside: 1 }),
    aProjectInList("planes", { last_run_at: "2026-01-04T03:04:05Z", threads_outside: 3 }),
    aProjectInList("boats", { archive_full: true }),
    aProjectInList("ships", { standing: "needs_person", lines_waiting: 1 }),
  ];
  server.gives.set(LIST, aProjectList(projects, counts));
  await open();
  const tiles = part("Projects").getAllByRole("link");
  expect(tiles.map((tile) => tile.getAttribute("href"))).toEqual(
    ["parking", "trains", "planes", "boats", "ships"].map((id) => `#/projects/${id}`),
  );
  const [parking, trains, planes, boats, ships] = tiles.map((tile) => tile.textContent);
  expect(parking).toBe("parkingneeds youLots.2 wait for you, 1 works");
  expect(trains).toBe("trainsworking2 work1 result not brought in by the server");
  // What the server did not bring in is said of a project at rest as well.
  expect(planes).toMatch(
    /^planesat restLast work .*3 results not brought in by the server$/,
  );
  expect(tiles[2]?.querySelector("time")?.dateTime).toBe("2026-01-04T03:04:05Z");
  // An archive that is full holds nobody up, so the project does not wait for a person.
  expect(boats).toBe("boatsat restNo work yetThe archive of its memory is full");
  // A line that is held while tasks wait in it needs a person too.
  expect(ships).toBe("shipsneeds you1 waits for you");
  // The numbers are those of the server. Nothing is archived, so no filter for it.
  const states = within(part("Projects").getByRole("group", { name: "State" }));
  expect(names(states, "button")).toEqual([
    "All 4",
    "Needs you 1",
    "Working 2",
    "At rest 1",
  ]);
});

test("the server narrows the projects by their state and by a text", async () => {
  const one = (name: string) => aProjectList([aProjectInList(name)]);
  server.gives.set(LIST, one("all"));
  server.gives.set(`${LIST}?state=working`, one("working"));
  server.gives.set(`${LIST}?state=working&text=car+park`, aProjectList([]));
  server.gives.set(`${LIST}?state=needs_person&text=car+park`, one("needs"));
  await open();
  const projects = part("Projects");
  const shown = () => names(projects, "heading").slice(1);
  expect(shown()).toEqual(["all"]);
  fireEvent.click(projects.getByRole("button", { name: /^Working/ }));
  await settle();
  expect(shown()).toEqual(["working"]);
  fireEvent.change(projects.getByLabelText("Find a project"), {
    target: { value: " car park " },
  });
  await settle();
  expect(projects.getByText("No project fits.")).toBeTruthy();
  fireEvent.click(projects.getByRole("button", { name: /^Needs you/ }));
  await settle();
  expect(shown()).toEqual(["needs"]);
});

test("many projects come in parts, and another filter begins anew", async () => {
  const many = (count: number) =>
    aProjectList(
      Array.from({ length: count }, (_, at) => aProjectInList(`p-${String(at + 1)}`)),
    );
  server.gives.set(LIST, many(45));
  server.gives.set(`${LIST}?state=at_rest`, many(30));
  await open();
  const projects = part("Projects");
  const shown = () => names(projects, "heading").slice(1);
  const rest = () =>
    projects.queryByRole("button", { name: "Show more" })?.parentElement?.textContent;
  expect(shown()).toHaveLength(20);
  expect(rest()).toBe("20 of 45Show more");
  projects.getByRole("button", { name: "Show more" }).focus();
  fireEvent.click(projects.getByRole("button", { name: "Show more" }));
  expect(shown()).toHaveLength(40);
  // Whoever asked with the keys goes on at the first new tile.
  expect(document.activeElement?.querySelector("h3")?.textContent).toBe("p-21");
  fireEvent.click(projects.getByRole("button", { name: "Show more" }));
  expect(shown()).toHaveLength(45);
  expect(rest()).toBeUndefined();
  fireEvent.click(projects.getByRole("button", { name: /^At rest/ }));
  await settle();
  expect(rest()).toBe("20 of 30Show more");
});

test("the list of projects stays current with what goes on", async () => {
  await open();
  expect(part("Projects").getByText("There is no project yet.")).toBeTruthy();
  server.gives.set(LIST, aProjectList([aProjectInList("parking")]));
  await tell({ what: "run", project_id: "parking" });
  expect(names(part("Projects"), "heading")).toEqual(["Projects", "parking"]);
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

test("the archived projects stand under a filter of their own", async () => {
  server.gives.set(LIST, aProjectList([aProjectInList("parking")], { archived: 1 }));
  const archived = aProjectInList("trial", {
    standing: "archived",
    archived_at: "2026-01-03T03:04:05Z",
  });
  server.gives.set(
    `${LIST}?state=archived`,
    aProjectList([archived], { every: 1, at_rest: 1, archived: 1 }),
  );
  await open();
  const projects = part("Projects");
  expect(names(projects, "link")).toEqual(["parkingat restNo work yet"]);
  expect(projects.getByRole("button", { name: /^All/ }).textContent).toBe("All 1");
  fireEvent.click(projects.getByRole("button", { name: "Archived 1" }));
  await settle();
  const [trial] = projects.getAllByRole("link");
  expect(trial?.className).toBe("card tile quiet");
  expect(trial?.getAttribute("href")).toBe("#/projects/trial");
  expect(trial?.textContent).toContain("trialarchivedIn the archive since");
});

test("a project in the archive alone still shows the filters", async () => {
  server.gives.set(LIST, aProjectList([], { archived: 1 }));
  await open();
  const projects = part("Projects");
  expect(projects.getByText("No project fits.")).toBeTruthy();
  expect(projects.getByRole("button", { name: "Archived 1" })).toBeTruthy();
});
