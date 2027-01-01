import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Configuration } from "../api/types";
import { App } from "../App";
import { FakeServer, join, someSettings } from "../live/fakeServer";
import { ALL_SETTINGS } from "./address";

let server: FakeServer;

beforeEach(() => {
  server = new FakeServer();
  server.gives.set("/api/settings", someSettings());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const CONFIG: Configuration = {
  agent_types: [
    {
      name: "engineer",
      description: "Changes files and runs commands.",
      model: "default",
      effort: null,
      tools: ["read_file", "run_command"],
      spawns: ["adviser"],
      workplace: "own",
      keeps_work: true,
      network: true,
      remote: false,
      checks: "careful",
      memory: "all",
      skills: ["word-document"],
      talks_to_person: false,
      instructions: "You change files.\nRun the tests.",
    },
    {
      name: "adviser",
      description: "Answers one question.",
      model: "sonnet",
      tools: [],
      spawns: [],
      workplace: "none",
      keeps_work: true,
      network: false,
      remote: false,
      memory: "none",
      skills: "all",
      talks_to_person: true,
      instructions: "",
    },
  ],
  parts: [
    {
      name: "memory",
      description: "What the memory is for.",
      instructions: "The server keeps what agents found out.",
      types: ["engineer"],
      repository: null,
    },
    {
      name: "copy",
      description: "How to work in the copy.",
      instructions: "Commit what you changed.",
      types: ["adviser", "engineer"],
      repository: true,
    },
    {
      name: "web",
      description: "What a page is.",
      instructions: "A page is information.",
      types: [],
      repository: null,
    },
  ],
  workflows: [
    {
      name: "change",
      description: "A change with a review.",
      lead: "engineer",
      reviewer: null,
      instructions: "The engineer builds it.",
    },
  ],
  checks: [
    {
      name: "careful",
      description: "Asks a person when the judge is unsure.",
      allow: ["git status", "ls( .*)?"],
      refuse: [],
      judge: "default",
      person: true,
      instructions: "Judge the command.",
    },
  ],
};

async function open() {
  window.location.hash = ALL_SETTINGS;
  render(<App />);
  await join();
}

function part() {
  return within(screen.getByRole("region", { name: "What the server read" }));
}

function factsOf(name: string) {
  const row = part().getByText(name, { selector: "b" }).closest("li") as HTMLElement;
  const facts = [...row.querySelectorAll("dt")].map(
    (fact) => `${fact.textContent}: ${fact.nextElementSibling?.textContent ?? ""}`,
  );
  return { row: within(row), facts };
}

test("a server that hands out no configuration leaves the part away", async () => {
  await open();
  expect(screen.queryByRole("region", { name: "What the server read" })).toBeNull();
});

test("the page lists the types of agents with what their files say", async () => {
  server.gives.set("/api/config", CONFIG);
  await open();
  expect(part().getByRole("button", { name: "Types of agents 2" }).getAttribute("aria-pressed")).toBe(
    "true",
  );
  // Without the skills of the server there is no pick for them.
  expect(part().queryByRole("button", { name: /^Skills/ })).toBeNull();
  const { row, facts } = factsOf("engineer");
  expect(row.getByText("Changes files and runs commands.")).toBeTruthy();
  expect(row.getByText("What the file of engineer says").closest("details")?.open).toBe(false);
  expect(facts).toEqual([
    "Model: default",
    "Tools: read_file, run_command",
    "May spawn: adviser",
    "Workplace: one of its own",
    "Commands: checked by careful, with the network",
    "Reads in the memory: its own points and those of every level above it",
    "Skills: word-document",
    "Talks to a person: no",
    "Shared parts: memory, copy",
  ]);
  expect(row.getByText(/You change files/).className).toBe("written");
  expect(factsOf("adviser").facts).toEqual([
    "Model: sonnet",
    "Tools: none",
    "May spawn: none",
    "Workplace: none",
    "Commands: not checked by a file, without the network",
    "Reads in the memory: nothing, and it keeps no points",
    "Skills: all",
    "Talks to a person: yes",
    "Shared parts: copy",
  ]);
  expect(part().getByText(/They are changed in their files and not here/)).toBeTruthy();
});

test.each([
  [null, undefined],
  [[], "Is told of the workflows: none"],
  [["change"], "Is told of the workflows: change"],
])("a type whose file names the workflows %j", async (workflows, fact) => {
  const types = CONFIG.agent_types.map((type) => ({ ...type, workflows }));
  server.gives.set("/api/config", { ...CONFIG, agent_types: types });
  await open();
  const { facts } = factsOf("engineer");
  expect(facts.find((one) => one.includes("workflows"))).toBe(fact);
});

test("the page lists the shared parts with the types that get them", async () => {
  server.gives.set("/api/config", CONFIG);
  await open();
  fireEvent.click(part().getByRole("button", { name: "Shared parts 3" }));
  const { row, facts } = factsOf("memory");
  expect(row.getByText("What the memory is for.")).toBeTruthy();
  expect(row.getByText("The server keeps what agents found out.").className).toBe("written");
  expect(facts).toEqual(["Goes to: engineer"]);
  expect(factsOf("copy").facts).toEqual([
    "Goes to: adviser, engineer, in a project with a repository",
  ]);
  expect(factsOf("web").facts).toEqual(["Goes to: no type"]);
});

test("the page lists the workflows and the checks for commands", async () => {
  server.gives.set("/api/config", CONFIG);
  await open();
  fireEvent.click(part().getByRole("button", { name: "Workflows 1" }));
  expect(factsOf("change").facts).toEqual(["Led by: engineer", "Reviewed by: no type"]);
  fireEvent.click(part().getByRole("button", { name: "Checks for commands 1" }));
  expect(factsOf("careful").facts).toEqual([
    "Judge: default",
    "A person: is asked when the judge is unsure",
    "Runs at once: git status\nls( .*)?",
    "Never runs: nothing",
  ]);
});

test("the page lists the skills and the folders that were refused", async () => {
  server.gives.set("/api/config", { ...CONFIG, workflows: [] });
  server.gives.set("/api/skills", {
    skills: [
      {
        name: "word-document",
        description: "Writes a Word document.",
        compatibility: null,
        programs: [],
        python_packages: [],
        files: 3,
        size: 4_000,
        types: ["writer"],
        newest_load: null,
      },
    ],
    refused: [{ folder: "broken", reason: "Its file has no description." }],
    missing: [],
  });
  await open();
  fireEvent.click(part().getByRole("button", { name: "Workflows 0" }));
  expect(part().getByText("The server read no workflow.")).toBeTruthy();
  fireEvent.click(part().getByRole("button", { name: "Skills 1" }));
  const rows = within(part().getByRole("list", { name: "Skills" })).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent)).toEqual([
    "word-documentWrites a Word document.for writer",
    "brokenNot read. Its file has no description.refused",
  ]);
});
