import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { Event, SkillLoad } from "../api/types";
import { App } from "../App";
import { FakeServer, aRun, join } from "../live/fakeServer";
import { FakeSocket } from "../live/fakeSocket";

beforeEach(async () => {
  new FakeServer().gives.set("/api/runs/one", aRun("one", { state: "running" }));
  window.location.hash = "#/runs/one";
  render(<App />);
  await join();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

/** What the server sends about the run, over the connection of its timeline. */
function follow(...sent: Event[]) {
  const socket = FakeSocket.to("/api/live/runs/one?after=0");
  act(() => {
    socket.onopen?.();
    for (const one of sent) socket.send(one);
  });
}

function frame(position: number) {
  return {
    position,
    contract: 6 as const,
    id: `event-${String(position)}`,
    run_id: "one",
    agent_id: "a",
    turn: 1,
    seq: position,
    time: "2026-01-02T03:04:05Z",
  };
}

interface Answer {
  text: string;
  succeeded?: boolean;
}

/** A call and its answer, and between them how a load went when there was one. */
function called(
  first: number,
  tool: string,
  given: object | string,
  { text, succeeded = true }: Answer,
  load?: Pick<SkillLoad, "loaded" | "missing">,
): Event[] {
  const both = { call_id: `call-${String(first)}`, tool };
  const written = typeof given === "string" ? given : JSON.stringify(given);
  return [
    {
      ...frame(first),
      kind: "tool_called",
      data: { ...both, arguments: { text: written, cut: false } },
    },
    ...(load === undefined
      ? []
      : [
          {
            ...frame(first + 1),
            kind: "skill_load_ended" as const,
            data: { call_id: both.call_id, skill: "letter", ...load },
          },
        ]),
    {
      ...frame(first + 2),
      kind: "tool_returned",
      by_user: null,
      data: { ...both, succeeded, result: { text, cut: false } },
    },
  ];
}

/** Each entry of the timeline without its time. */
function entries() {
  const timeline = screen.getByRole("log", { name: "The timeline of the run" });
  return within(timeline)
    .getAllByRole("listitem")
    .map((entry) => {
      const title = entry.querySelector("header strong")?.textContent;
      const time = entry.querySelector("header time")?.textContent ?? "";
      return [title, entry.textContent.replace(title ?? "", "").replace(time, "").trim()];
    });
}

const NONE = { programs: [], python_packages: [] };

test("the timeline names the skill that an agent loaded, in one entry for the call", () => {
  follow(
    ...called(1, "load_skill", { name: "letter" }, { text: "Write." }, { loaded: true, missing: NONE }),
    ...called(4, "load_skill", { name: "letter" }, { text: "Write." }, { loaded: true, missing: null }),
    ...called(
      7,
      "load_skill",
      { name: "letter" },
      { text: "Write." },
      { loaded: true, missing: { programs: ["pandoc"], python_packages: [] } },
    ),
  );
  const title = "The agent loaded the skill letter";
  expect(entries()).toEqual([
    [title, "ResultWrite."],
    [title, "ResultWrite."],
    [title, "The image of the sandbox lacked the program pandoc.ResultWrite."],
  ]);
});

test("a load that was refused is visible as such, and its answer says why", () => {
  const why = "The skill letter is not loaded. The sandbox lacks the program pandoc.";
  follow(
    ...called(
      1,
      "load_skill",
      { name: "letter" },
      { text: why, succeeded: false },
      { loaded: false, missing: { programs: ["pandoc"], python_packages: [] } },
    ),
    // For a name that the agent may not use no load begins.
    ...called(4, "load_skill", { name: "maps" }, { text: "There is none.", succeeded: false }),
  );
  expect(entries()).toEqual([
    ["The agent could not load the skill letter", `The call failed${why}`],
    ["The agent could not load the skill maps", "The call failedThere is none."],
  ]);
});

test("a file of a skill is named with the skill, and with the line where it begins", () => {
  const file = { skill: "letter", path: "scripts/make.py" };
  follow(
    ...called(1, "read_skill_file", file, { text: "1\tprint()" }),
    ...called(4, "read_skill_file", { ...file, first_line: 201 }, { text: "201\tend()" }),
    ...called(7, "read_skill_file", file, { text: "No such file.", succeeded: false }),
  );
  expect(entries()).toEqual([
    ["The agent read scripts/make.py of the skill letter", "Result1\tprint()"],
    ["The agent read scripts/make.py of the skill letter, from line 201 on", "Result201\tend()"],
    ["The agent could not read scripts/make.py of the skill letter", "The call failedNo such file."],
  ]);
  fireEvent.click(screen.getByRole("button", { name: "Tools" }));
  expect(entries()).toHaveLength(3);
});

test("a call that cannot be read, and one without an answer, stand there as they are", () => {
  const [begun] = called(10, "load_skill", { name: "letter" }, { text: "" });
  if (begun === undefined) throw new Error("There is no call.");
  follow(
    ...called(1, "load_skill", "{", { text: "No." }),
    ...called(4, "read_skill_file", { skill: "letter" }, { text: "No path.", succeeded: false }),
    ...called(7, "load_skill", {}, { text: "No name.", succeeded: false }),
    begun,
  );
  expect(entries().map(([title]) => title)).toEqual([
    "Tool load_skill",
    "Tool read_skill_file",
    "Tool load_skill",
    "Tool load_skill",
  ]);
});
