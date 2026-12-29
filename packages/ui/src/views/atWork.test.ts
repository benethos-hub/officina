import { expect, test } from "vitest";

import type { Agent } from "../api/types";
import { anAgent } from "../live/fakeServer";
import { atWork } from "./atWork";

const waiting = { state: "waiting" } as const;
const command = { step: 1, call_id: "call", command: "ls", reason: "" };

test.each<[string, Agent[], string[]]>([
  ["nobody", [], []],
  ["the first agent", [anAgent("a", null)], ["a"]],
  ["nobody once the run ended", [anAgent("a", null, { state: "failed" })], []],
  [
    "the one that the first agent waits for",
    [anAgent("a", null, waiting), anAgent("b", "a", waiting), anAgent("c", "b")],
    ["c"],
  ],
  [
    "each that is not at its end",
    [
      anAgent("a", null, waiting),
      anAgent("b", "a"),
      anAgent("c", "a", { state: "finished" }),
      anAgent("d", "a", { state: "ready" }),
    ],
    ["b", "d"],
  ],
  [
    "the first agent while results are on their way to it",
    [anAgent("a", null, waiting), anAgent("b", "a", { state: "finished" })],
    ["a"],
  ],
  [
    "one that asks a person",
    [
      anAgent("a", null, { ...waiting, question: "Which?" }),
      anAgent("b", "a", { state: "ready" }),
    ],
    ["a"],
  ],
  [
    "one with a command that waits for a verdict",
    [anAgent("a", null, { ...waiting, commands: [command] })],
    ["a"],
  ],
])("a message goes to %s", (_, agents, expected) => {
  expect(atWork(agents).map((agent) => agent.id)).toEqual(expected);
});
