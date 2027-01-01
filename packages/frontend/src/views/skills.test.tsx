import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Project, Skill, SkillList, SkillLoad } from "../api/types";
import { App } from "../App";
import {
  FakeServer,
  aProject,
  aRun,
  aSkill,
  aSkillList,
  join,
  settle,
  tell,
} from "../live/fakeServer";

const PATH = "/api/projects/parking";
const ON_ITS_NAME = "There is no skill with this name.";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const LETTER = aSkill("letter", {
  description: "Writes a letter.",
  programs: ["pandoc"],
  python_packages: ["python-docx", "lxml"],
  files: 3,
  size: 24_800,
  types: ["engineer", "writer"],
});

async function open(
  skills: Skill[],
  changes: Partial<Project> = {},
  wrong: Partial<SkillList> = {},
) {
  server.gives.set("/api/skills", aSkillList(skills, wrong));
  server.gives.set(PATH, aProject("parking", changes));
  window.location.hash = "#/projects/parking/skills";
  render(<App />);
  await join();
}

function card() {
  return within(screen.getByRole("region", { name: "Skills" }));
}

async function press(name: string) {
  fireEvent.click(card().getByRole("button", { name }));
  await settle();
}

function rows(): HTMLDetailsElement[] {
  const list = card().queryByRole("list", { name: "Skills" });
  return [...(list?.querySelectorAll("details") ?? [])];
}

/** The line of each skill: its name, what it does and how it stands here. */
function lines() {
  return rows().map((row) => row.querySelector("summary")?.textContent);
}

/** Open the row of a skill and return what it says, by the names in front. */
async function factsOf(row: HTMLDetailsElement | undefined) {
  if (row === undefined) throw new Error("There is no such row.");
  row.open = true;
  fireEvent(row, new Event("toggle"));
  await settle();
  const names = [...row.querySelectorAll("dt")].map((one) => one.textContent);
  const values = [...row.querySelectorAll("dd")].map((one) => one.textContent);
  return Object.fromEntries(names.map((name, index) => [name, values[index]]));
}

function boxes() {
  return card()
    .getAllByRole<HTMLInputElement>("checkbox")
    .map((box) => [box.closest("label")?.textContent, box.checked]);
}

test("the card says what a skill is, and what each one does and needs", async () => {
  await open([LETTER, aSkill("maps", { compatibility: "Needs a map.", types: [] })]);
  expect(card().getByText(/^A skill says how one kind of work is done well\./)).toBeTruthy();
  expect(card().getByText(/^In this project every skill is on, also one/)).toBeTruthy();
  expect(lines()).toEqual([
    "letterWrites a letter.on",
    "mapsDoes maps well.no type allows it",
  ]);
  const [letter, maps] = rows();
  expect(await factsOf(letter)).toEqual({
    Needs: "the program pandoc and the Python packages python-docx, lxml",
    For: "agents of the types engineer, writer",
    "Newest load": "No agent has loaded it yet.",
    Size: "3 files, 25 kB",
  });
  expect(await factsOf(maps)).toEqual({
    Needs: "It names nothing.",
    "Works where": "Needs a map.",
    For: "No type of agent allows it, so no agent can load it.",
    "Newest load": "No agent has loaded it yet.",
    Size: "1 file, 2 kB",
  });
});

test("a skill says how its newest load went", async () => {
  const load = (changes: Partial<SkillLoad>): SkillLoad => ({
    time: "2026-01-02T03:04:05Z",
    run_id: "cars-2",
    agent_id: "worker",
    loaded: true,
    missing: null,
    ...changes,
  });
  const when = new Date("2026-01-02T03:04:05Z").toLocaleString();
  const lacks = { programs: [], python_packages: ["python-docx"] };
  const ofThread = { thread_id: "cars", thread: "Count cars", place: 2 };
  server.gives.set("/api/runs/cars-2", aRun("cars-2", { ...ofThread, project_id: "parking" }));
  server.gives.set(
    "/api/runs/other",
    aRun("other", { ...ofThread, project_id: "trains", project: "trains" }),
  );
  server.gives.set("/api/runs/of-chat", aRun("of-chat", { project_id: null, project: null }));
  await open([
    aSkill("good", { newest_load: load({ missing: { programs: [], python_packages: [] } }) }),
    aSkill("added", { newest_load: load({ run_id: "other", missing: lacks }) }),
    aSkill("refused", { newest_load: load({ loaded: false, missing: lacks }) }),
    aSkill("why", { newest_load: load({ loaded: false, run_id: "of-chat" }) }),
  ]);
  expect(lines().map((line) => line?.replace(/^.*well\./, ""))).toEqual([
    "on",
    "on",
    "could not be loaded",
    "could not be loaded",
  ]);
  // The run is asked for when a person opens the row.
  expect(server.asked).not.toContain("/api/runs/cars-2");
  const said: (string | undefined)[] = [];
  for (const row of rows()) said.push((await factsOf(row))["Newest load"]);
  const lacked = "The image of the sandbox lacked the Python package python-docx.";
  expect(said).toEqual([
    `It was loaded in run 2 of Count cars, ${when}`,
    `It was loaded in run 2 of Count cars in the project trains, ${when}${lacked}`,
    `It could not be loaded in run 2 of Count cars, ${when}${lacked}`,
    `It could not be loaded in run 1 of thread fees, ${when}The timeline of the run says why.`,
  ]);
  expect(rows()[0]?.querySelector("a")?.getAttribute("href")).toBe("#/runs/cars-2");
  // A run that loads one tells of itself.
  server.gives.set("/api/skills", aSkillList([aSkill("good")]));
  await tell({ what: "run", run_id: "cars-2" });
  expect(rows()).toHaveLength(1);
});

test("a project that chose its skills shows which are on, and the names without one", async () => {
  await open([LETTER, aSkill("maps")], { skills: ["maps", "slides"] });
  expect(card().getByText(/^A person chose the skills of this project\./)).toBeTruthy();
  expect(lines()).toEqual(["letterWrites a letter.off", "mapsDoes maps well.on"]);
  const lost = card().getByRole("list", { name: "Names without a skill" });
  expect(lost.textContent).toBe(`slides${ON_ITS_NAME}`);
  // Nothing of that is wrong at the server.
  expect(card().queryByRole("region")).toBeNull();
});

test("a person leaves a skill out and puts all of them on again", async () => {
  await open([LETTER, aSkill("maps"), aSkill("tables")]);
  await press("Change");
  const which = card().getByLabelText("Which skills are on in this project");
  expect(document.activeElement).toBe(which);
  expect(card().queryAllByRole("checkbox")).toEqual([]);
  fireEvent.change(which, { target: { value: "ticked" } });
  // Whoever begins to choose has all of them.
  expect(boxes()).toEqual([
    ["letter", true],
    ["maps", true],
    ["tables", true],
  ]);
  const maps = card().getByLabelText("maps");
  expect(document.getElementById(maps.getAttribute("aria-describedby") ?? "")?.textContent).toBe(
    "Does maps well.",
  );
  fireEvent.click(maps);
  server.gives.set(PATH, aProject("parking", { skills: ["letter", "tables"] }));
  await press("Keep the skills");
  expect(server.sent).toEqual([
    { method: "PATCH", path: PATH, body: { skills: ["letter", "tables"] } },
  ]);
  await tell({ what: "project", project_id: "parking" });
  expect(lines()[1]).toBe("mapsDoes maps well.off");
  await press("Change");
  fireEvent.change(card().getByLabelText("Which skills are on in this project"), {
    target: { value: "all" },
  });
  await press("Keep the skills");
  expect(server.sent[1]?.body).toEqual({ skills: "all" });
});

test("a name without a skill can be taken out, and so can every skill", async () => {
  await open([aSkill("maps", { types: [] })], { skills: ["maps", "slides"] });
  await press("Change");
  expect(boxes()).toEqual([
    ["maps", true],
    ["slides", true],
  ]);
  expect(card().getByText(/No type of agent allows it\./)).toBeTruthy();
  expect(card().getByText(ON_ITS_NAME)).toBeTruthy();
  fireEvent.click(card().getByLabelText("slides"));
  expect(card().queryByText("The agents of this project load no skill.")).toBeNull();
  fireEvent.click(card().getByLabelText("maps"));
  expect(card().getByText("The agents of this project load no skill.")).toBeTruthy();
  server.answers.set(PATH, { status: 409, body: { detail: "The project is in the archive." } });
  await press("Keep the skills");
  expect(server.sent[0]?.body).toEqual({ skills: [] });
  expect(card().getByRole("alert").textContent).toBe("The project is in the archive.");
  await press("Cancel");
  expect(lines()).toHaveLength(1);
});

test("what is wrong at the server stands below, and concerns every project", async () => {
  await open([LETTER], {}, {
    refused: [{ folder: "slides", reason: "Its name is slide, and not that of its folder." }],
    missing: [
      { name: "maps", type: "engineer", project_id: null, project: null },
      { name: "signs", type: null, project_id: "trains", project: "trains" },
    ],
  });
  const wrong = card().getByRole("region", { name: "Not usable" });
  expect(wrong.querySelector(".hint")?.textContent).toMatch(/^This concerns the whole server/);
  expect(within(wrong).getAllByRole("listitem").map((one) => one.textContent)).toEqual([
    "slidesIts name is slide, and not that of its folder.",
    `mapsThe type engineer names it. ${ON_ITS_NAME}`,
  ]);
});

test("without any skill the card says where one is put", async () => {
  await open([]);
  expect(card().getByText(/^There is none yet\./).textContent).toMatch(
    /a folder below skills in the configuration of the server/,
  );
  expect(card().queryByRole("button")).toBeNull();
  // A name that leads to none can be taken out all the same.
  cleanup();
  await open([], { skills: ["slides"] });
  await press("Change");
  expect(boxes()).toEqual([["slides", true]]);
});

test("the skills of an archived project can be changed, as its other settings", async () => {
  await open([LETTER], { archived_at: "2026-01-03T03:04:05Z", skills: ["letter"] });
  expect(lines()).toEqual(["letterWrites a letter.on"]);
  await press("Change");
  expect(boxes()).toEqual([["letter", true]]);
});

test("the tab of the skills counts those that an agent can load", async () => {
  const tab = () =>
    within(screen.getByRole("navigation", { name: "Context of parking" })).getByRole("link", {
      current: "page",
    }).textContent;
  // No type of agent allows the last one.
  const skills = [LETTER, aSkill("maps"), aSkill("signs", { types: [] })];
  await open(skills);
  expect(document.title).toBe("Skills of parking - Officina");
  expect(tab()).toBe("Skills 2");
  server.gives.set(PATH, aProject("parking", { skills: ["letter", "signs", "slides"] }));
  await tell({ what: "project", project_id: "parking" });
  expect(tab()).toBe("Skills 1");
  server.gives.set(PATH, aProject("parking", { skills: [] }));
  await tell({ what: "project", project_id: "parking" });
  expect(tab()).toBe("Skills");
});

test("a server that knows no skills has the page say so", async () => {
  const older = aProject("parking");
  delete older.skills;
  server.gives.set(PATH, older);
  window.location.hash = "#/projects/parking/skills";
  render(<App />);
  await join();
  expect(screen.getByText(/^The server is older than this page\./)).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Skills" })).toBeNull();
});
