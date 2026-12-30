// What became of the points of a run.

import type { Agent, Point, PointStep } from "../api/types";
import { nameAgents } from "./AgentTree";

/** What a page knows of the memory of a run. */
export interface Known {
  /** The points of all its agents, by their numbers. */
  points: Map<number, Point>;
  /** The names of its agents, by their ids. */
  names: Map<string, string>;
  /** It is a run of the console. Its agents decide on the memory of the project. */
  inConsole: boolean;
  /** The project of the run. A run can have none. */
  projectId: string | null;
  /**
   * The run is at its end and its points are loaded. One that is missing then was removed
   * when a person cleared the archive.
   */
  isWhole: boolean;
}

/** Null stands for points that are not loaded, or that the server does not give. */
export function knownOf(
  points: Point[] | null,
  agents: Agent[],
  {
    inConsole = false,
    projectId = null,
    isWhole = false,
  }: Partial<Omit<Known, "points" | "names">> = {},
): Known {
  return {
    points: new Map(points?.map((point) => [point.id, point])),
    names: nameAgents(agents),
    inConsole,
    projectId,
    isWhole,
  };
}

/** Where the points of the first agent of a run go when the run ends. */
export function sayAbove({ inConsole }: Known): string {
  return inConsole ? "the project" : "the thread";
}

/** The point that the agent above made from one, unless it took that back. */
function entryOf(point: Point, { points }: Known): Point | undefined {
  const entry = point.taken_in_as === null ? undefined : points.get(point.taken_in_as);
  return entry?.state === "taken_back" ? undefined : entry;
}

/** What became of a point at its own level. One that is in use needs no word. */
const STATES = {
  in_use: null,
  taken_back: "taken back",
  out_of_date: "out of date",
  offered: "offered",
  left_out: "left out",
  blocked: "blocked",
} as const satisfies Record<Point["state"], string | null>;

/** What the level above did with a point that it was handed. */
const ABOVE = {
  undecided: "not decided",
  taken_in: "taken in",
  left: "left",
  // The first agent of a run hands its points to the thread, or from the console to the
  // project.
  handed_on: "handed on",
} as const satisfies Record<NonNullable<Point["above"]>, string>;

type OneOf<Words> = Words[keyof Words];

/** What became of a point, or null while nothing did. */
export function fateOf(
  point: Point,
  known: Known,
): OneOf<typeof STATES> | OneOf<typeof ABOVE> {
  const state = STATES[point.state];
  if (state !== null || point.above === null) return state;
  // The agent above can have taken back what it made from the point.
  if (point.above === "taken_in" && entryOf(point, known) === undefined) return ABOVE.left;
  return ABOVE[point.above];
}

/**
 * The point that says what became of a finding.
 *
 * An agent that takes a finding in has a point of its own for it. There it sets the
 * outcome, or it hands that one further up. The finding itself stays as it was.
 */
export function newestOf(finding: Point, known: Known): Point {
  const entry = entryOf(finding, known);
  return entry === undefined ? finding : newestOf(entry, known);
}

const LED_TO: Partial<Record<Point["state"], PointStep["what"][]>> = {
  in_use: ["written", "put_to_use"],
  left_out: ["left_out"],
  out_of_date: ["replaced", "out_of_date"],
  blocked: ["blocked"],
};

/** The newest decision that led to the state of an entry. An offer comes without one. */
export function stepTo({ state, steps }: Point): PointStep | undefined {
  return steps.findLast(({ what }) => LED_TO[state]?.includes(what));
}

/** What the coordinator marks itself is handed on. What a thread marks is offered. */
export function isOfConsole({ steps }: Point): boolean {
  return steps[0]?.what === "handed_on";
}

export interface StepOfStory {
  step: PointStep;
  /** The point that it was done to. */
  point: Point;
  /** The words that the point got, when they are not the ones of today. */
  words: string | null;
}

/** On the way to the project the server moves a point by itself. Nobody decides it. */
const MOVES = new Set<PointStep["what"]>(["handed_on", "offered"]);

/** What brings a point to its project. A clearing of the archive leaves it as it is too. */
const NO_CHANGE = new Set<PointStep["what"]>([
  ...MOVES,
  "written",
  "asked",
  "original_removed",
]);

/**
 * When a point of a project was last changed. Null when nothing happened after it was
 * taken into the memory or left out.
 */
export function lastChange({ steps }: Point): string | null {
  const [first, ...later] = steps.filter(({ what }) => !NO_CHANGE.has(what));
  const isDecided = first?.what === "put_to_use" || first?.what === "left_out";
  return (later.at(-1) ?? (isDecided ? undefined : first))?.time ?? null;
}

/**
 * Everything that was done with a point: to those that it was made from, to itself and
 * to those that were made from it.
 */
export function storyOf(point: Point, known: Known): StepOfStory[] {
  const line = [...below(point, known), point, ...above(point, known)];
  // One decision can be noted at several of them: when a point is taken in, and when an
  // entry loses its place in the project and in its thread. The newest one tells it.
  const tells = new Map(line.flatMap((one) => one.steps.map((step) => [keyOf(step), one])));
  return line
    .flatMap((one) => one.steps.map((step, index) => ({ step, point: one, index })))
    .filter(({ step, point: one }) => tells.get(keyOf(step)) === one)
    .filter(({ step }) => point.level !== "project" || !MOVES.has(step.what))
    .map(({ step, point: one, index }) => {
      const words = newWords(one, index, known);
      return { step, point: one, words: words === point.text ? null : words };
    })
    .sort((one, other) => Date.parse(one.step.time) - Date.parse(other.step.time));
}

function keyOf({ decision, what }: PointStep): string {
  return `${decision} ${what}`;
}

/** What a point was made from, the first one first. */
function below(point: Point, known: Known): Point[] {
  const original = point.made_from === null ? undefined : known.points.get(point.made_from);
  return original === undefined ? [] : [...below(original, known), original];
}

function above(point: Point, known: Known): Point[] {
  return [...known.points.values()]
    .filter((one) => one.made_from === point.id)
    .flatMap((one) => [one, ...above(one, known)]);
}

/** The words that a step brought, or null when it left them as they were. */
function newWords(point: Point, index: number, { points }: Known): string | null {
  if (index > 0 && point.steps[index]?.words_before === null) return null;
  const next = point.steps.slice(index + 1).find((step) => step.words_before !== null);
  const words = next?.words_before ?? point.text;
  const original = point.made_from === null ? undefined : points.get(point.made_from);
  return index === 0 && original?.text === words ? null : words;
}

/** Say what an agent handed up at its end, or null when that was nothing. */
export function sayHanded(agent: Agent, known: Known): string | null {
  const { points, names } = known;
  const handed = [...points.values()].filter(
    (point) => point.agent?.id === agent.id && point.above !== null,
  );
  if (handed.length === 0) return null;
  const findings = handed.filter((point) => point.kind === "finding").length;
  const said = [
    count(handed.length - findings, "point"),
    count(findings, "finding"),
  ].filter((part) => part !== null);
  const above =
    agent.parent_id === null
      ? sayAbove(known)
      : (names.get(agent.parent_id) ?? "the agent above it");
  return `It handed ${said.join(" and ")} to ${above}.`;
}

function count(number: number, one: string): string | null {
  return number === 0 ? null : `${String(number)} ${one}${number === 1 ? "" : "s"}`;
}
