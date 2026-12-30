// What an agent did with the memory, in words for a person.

import type { ReactNode } from "react";

import type { Event, Point } from "../api/types";
import { Fold } from "../blocks/Fold";
import type { ToolReturned } from "../live/events";
import { FoundPoints, OnePoint } from "./FoundPoints";
import { evidenceIn, kindIn, numberIn, numbersIn, read, textIn } from "./given";
import type { Given } from "./given";
import { showHidden } from "./hidden";
import { KINDS } from "./kinds";
import "./memory.css";
import type { Known } from "./ofPoints";
import { RestsOn } from "./RestsOn";
import { TextOfPoint } from "./TextOfPoint";
import { Result, isLong, sayLines } from "./TextOfRun";

interface Said {
  title: string;
  body: ReactNode;
}

type ToolCalled = Extract<Event, { kind: "tool_called" }>;

/**
 * Say what a call of the memory did.
 *
 * Null stands for a call that did nothing or whose arguments cannot be read, since they
 * are cut off or have a form that this page does not know. It is shown as the call of
 * any other tool.
 */
export function sayMemoryCall(
  call: ToolCalled,
  result: ToolReturned,
  known: Known,
): Said | null {
  const given = read(call.data.arguments.text);
  if (given === null || !result.data.succeeded) return null;
  switch (call.data.tool) {
    case "mark_point":
      return marked(given, known);
    case "change_point":
      return changed(given, known);
    case "take_back_point":
      return takenBack(given, known);
    case "take_in_point":
      return takenIn(given, known);
    case "leave_points":
      return left(given, known);
    case "set_outcome":
      return outcomeSet(given, known);
    case "search_memory":
      return {
        title: `The agent searched the memory for "${showHidden(textIn(given, "words") ?? "")}"`,
        body: <FoundPoints result={result} placed />,
      };
    case "list_points":
      return {
        title: `The agent listed ${sayList(given)}`,
        body: <FoundPoints result={result} />,
      };
    case "read_child":
      return {
        title: `The agent listed the points of ${nameOf(textIn(given, "agent_id"), known)}`,
        body: <FoundPoints result={result} />,
      };
    case "read_point":
      return {
        title: `The agent read ${sayPoint(numberIn(given, "point"), known)}`,
        body: <Result event={result} />,
      };
    default:
      return null;
  }
}

function marked(given: Given, known: Known): Said | null {
  const kind = kindIn(given);
  const text = textIn(given, "text");
  if (kind === null || text === null) return null;
  if (kind === "note") {
    return { title: "The agent wrote a note for itself", body: <Note text={text} /> };
  }
  const corrects = numberIn(given, "corrects");
  return {
    title: `The agent marked ${KINDS[kind].one}`,
    body: (
      <>
        <p>{showHidden(text)}</p>
        <Because given={given} />
        {corrects !== null && (
          <p className="because">
            It puts right: <TextOfPoint number={corrects} known={known} />
          </p>
        )}
      </>
    ),
  };
}

function changed(given: Given, known: Known): Said {
  const number = numberIn(given, "point");
  const text = textIn(given, "text");
  const point = pointOf(number, known);
  return {
    title: `The agent changed ${sayPoint(number, known)}`,
    body: (
      <>
        {text !== null && point?.kind === "note" && <Note text={text} />}
        {text !== null && point?.kind !== "note" && <p>{showHidden(text)}</p>}
        {text === null && point !== undefined && <Quoted text={point.text} />}
        <Because given={given} />
      </>
    ),
  };
}

function takenBack(given: Given, known: Known): Said {
  const number = numberIn(given, "point");
  const point = pointOf(number, known);
  return {
    title: `The agent took back ${sayPoint(number, known)}`,
    body: (
      <>
        {point !== undefined && <Quoted text={point.text} />}
        <Because given={given} />
      </>
    ),
  };
}

function takenIn(given: Given, known: Known): Said {
  const number = numberIn(given, "point");
  const point = pointOf(number, known);
  const ownWords = textIn(given, "text");
  const words = ownWords ?? point?.text;
  const replaces = numberIn(given, "replaces");
  return {
    title: `The agent took in ${sayPoint(number, known)}${sayFrom([point], known)}`,
    body: (
      <>
        {words !== undefined && (
          <p>
            {showHidden(words)}
            {ownWords !== null && <small className="aside"> (in its own words)</small>}
          </p>
        )}
        <Because given={given} />
        {replaces !== null && (
          <p className="because">
            It takes the place of: <TextOfPoint number={replaces} known={known} />
          </p>
        )}
      </>
    ),
  };
}

function left(given: Given, known: Known): Said | null {
  const numbers = numbersIn(given, "points");
  // The server says itself that such a call left nothing.
  if (numbers.length === 0) return null;
  const points = numbers.map((number) => pointOf(number, known));
  const [only] = numbers;
  const what =
    numbers.length === 1 && only !== undefined
      ? sayPoint(only, known)
      : `${String(numbers.length)} points`;
  return {
    title: `The agent left ${what}${sayFrom(points, known)}`,
    body: (
      <>
        <ul className="given">
          {points.map(
            (point) =>
              point !== undefined && (
                <OnePoint key={point.id} kind={point.kind} text={point.text} />
              ),
          )}
        </ul>
        <Because given={given} />
      </>
    ),
  };
}

function outcomeSet(given: Given, known: Known): Said | null {
  const point = pointOf(numberIn(given, "point"), known);
  const finding = `a finding of ${nameOf(point?.found_by?.id ?? null, known)}`;
  const did = {
    settled: `settled ${finding}`,
    dropped: `dropped ${finding}`,
    open: `left ${finding} open`,
  }[textIn(given, "outcome") ?? ""];
  if (did === undefined) return null;
  return {
    title: `The agent ${did}`,
    body: (
      <>
        {point !== undefined && <Quoted text={point.text} />}
        <Because given={given} />
      </>
    ),
  };
}

function sayList(given: Given): string {
  const kind = kindIn(given);
  const what = kind === null ? "points" : KINDS[kind].many;
  switch (textIn(given, "level")) {
    case "own":
      return `its own ${what}`;
    case "tree":
      return `the ${what} of the agents above it`;
    case "thread":
      return `the ${what} of its thread`;
    default:
      return `the ${what} of its project`;
  }
}

function pointOf(number: number | null, { points }: Known): Point | undefined {
  return number === null ? undefined : points.get(number);
}

/** Name a point by its kind. One that is not of this run is known by its number alone. */
function sayPoint(number: number | null, known: Known): string {
  if (number === null) return "a point";
  const point = pointOf(number, known);
  return point === undefined ? `point ${String(number)}` : KINDS[point.kind].one;
}

/** Say whose points they are, with a space before it. */
function sayFrom(points: (Point | undefined)[], known: Known): string {
  const from = points.flatMap((point) =>
    point?.agent == null ? [] : [nameOf(point.agent.id, known)],
  );
  return from.length === 0 ? "" : ` of ${[...new Set(from)].join(" and ")}`;
}

function nameOf(id: string | null, { names }: Known): string {
  return (id === null ? undefined : names.get(id)) ?? "another agent";
}

function Quoted({ text }: { text: string }) {
  return <p className="quoted">{showHidden(text)}</p>;
}

/** A note can be long. It is folded as any long text of a run. */
function Note({ text }: { text: string }) {
  if (!isLong(text)) return <Quoted text={text} />;
  return (
    <Fold summary={`The note, ${sayLines(text)}`}>
      <Quoted text={text} />
    </Fold>
  );
}

/** Why the agent did it, and what a point rests on. */
function Because({ given }: { given: Given }) {
  const reason = textIn(given, "reason");
  const evidence = evidenceIn(given);
  return (
    <>
      {reason !== null && <p className="because">{showHidden(reason)}</p>}
      {evidence.length > 0 && (
        <p className="because">
          It rests on <RestsOn evidence={evidence} />.
        </p>
      )}
    </>
  );
}
