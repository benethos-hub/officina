// What an agent did with the memory, in words for a person.

import type { ReactNode } from "react";

import type { Event, Point } from "../api/types";
import { Fold } from "../blocks/Fold";
import type { ToolReturned } from "../live/events";
import { noteIn } from "../live/notes";
import { usePoint } from "../live/points";
import { FoundPoints, OnePoint } from "./FoundPoints";
import { evidenceIn, kindIn, numberIn, numbersIn, read, textIn } from "./given";
import type { Given } from "./given";
import { showHidden } from "./hidden";
import { KINDS } from "./kinds";
import { LinkToEntry, LinkToNote, LinkToPoint } from "./LinkToPoint";
import "./memory.css";
import type { Known } from "./ofPoints";
import { RestsOn } from "./RestsOn";
import { TextOfPoint } from "./TextOfPoint";
import { Result, isLong, withLines } from "./TextOfRun";
import { sayWhenNeeded } from "./WhenNeeded";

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
  const { tool } = call.data;
  const given = read(call.data.arguments.text);
  if (given === null || !result.data.succeeded) return null;
  const note = noteIn(result.data.result.text);
  const did = TO_NOTES[tool];
  if (note !== null && did !== undefined) {
    return { title: `The agent ${did}`, body: <OfNote number={note} given={given} known={known} /> };
  }
  switch (tool) {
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
    case "mark_out_of_date":
      return outOfDate(given, known);
    case "ask_about_point":
      return askedAbout(given, known);
    case "set_outcome":
      return outcomeSet(given, known);
    case "search_memory":
      return {
        title: `The agent searched the memory for "${showHidden(textIn(given, "words") ?? "")}"`,
        body: <FoundPoints result={result} known={known} placed />,
      };
    case "list_points":
      return {
        title: `The agent listed ${sayList(given, known)}`,
        body: <FoundPoints result={result} known={known} />,
      };
    case "read_child":
      return {
        title: `The agent listed the points of ${nameOf(textIn(given, "agent_id"), known)}`,
        body: <FoundPoints result={result} known={known} />,
      };
    case "read_point": {
      const what = note === null ? sayPoint(numberIn(given, "point"), known) : KINDS.note.one;
      return { title: `The agent read ${what}`, body: <Result event={result} /> };
    }
    default:
      return null;
  }
}

/** What a coordinator did with one of its notes, by the tool. */
const TO_NOTES: Partial<Record<string, string>> = {
  write_note: "wrote a note",
  change_point: "changed a note",
  take_back_point: "took a note back",
};

interface OfNoteProps {
  number: number;
  given: Given;
  known: Known;
}

/** The words that a note got, or those that it had when it was taken back. */
function OfNote({ number, given, known: { projectId } }: OfNoteProps) {
  const text = textIn(given, "text");
  return (
    <>
      {text === null ? <WordsOfNote number={number} /> : <Note text={text} />}
      <Because given={given} />
      {projectId !== null && (
        <p className="because">
          It is <LinkToNote projectId={projectId} number={number} />.
        </p>
      )}
    </>
  );
}

function WordsOfNote({ number }: { number: number }) {
  const { data: note } = usePoint(number);
  return note !== null && <Note text={note.text} />;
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
        {text === null && <WordsOf point={point} known={known} />}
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
        <WordsOf point={point} known={known} />
        <Because given={given} />
      </>
    ),
  };
}

function takenIn(given: Given, known: Known): Said {
  const number = numberIn(given, "point");
  const point = pointOf(number, known);
  const what = sayPoint(number, known);
  const ownWords = textIn(given, "text");
  const words = ownWords ?? point?.text;
  const replaces = numberIn(given, "replaces");
  return {
    title: known.inConsole
      ? `The agent took ${what} into the memory of the project`
      : `The agent took in ${what}${sayFrom([point], known)}`,
    body: (
      <>
        {words === undefined && known.inConsole && number !== null && (
          <OfProject numbers={[number]} />
        )}
        {words === undefined && !known.inConsole && <WordsOf point={point} known={known} />}
        {words !== undefined && (
          <p>
            {showHidden(words)}
            {ownWords !== null && (
              <small className="aside">
                {" (in its own words"}
                {known.inConsole && known.projectId !== null && number !== null && (
                  <>
                    , <LinkToEntry projectId={known.projectId} number={number} />
                  </>
                )}
                )
              </small>
            )}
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
  const numbers = [...new Set(numbersIn(given, "points"))];
  // The server says itself that such a call left nothing.
  if (numbers.length === 0) return null;
  const points = numbers.map((number) => pointOf(number, known));
  const [only] = numbers;
  const what =
    numbers.length === 1 && only !== undefined
      ? sayPoint(only, known)
      : `${String(numbers.length)} points`;
  return {
    title: known.inConsole
      ? `The agent left ${what} out of the memory of the project`
      : `The agent left ${what}${sayFrom(points, known)}`,
    body: (
      <>
        {known.inConsole ? (
          <OfProject numbers={numbers} />
        ) : (
          <OfRun points={points} known={known} />
        )}
        <Because given={given} />
      </>
    ),
  };
}

/** Only a coordinator does this, to an entry of the project. */
function outOfDate(given: Given, known: Known): Said | null {
  const number = numberIn(given, "point");
  if (number === null) return null;
  return {
    title: `The agent said that ${sayPoint(number, known)} does not hold any more`,
    body: (
      <>
        <OfProject numbers={[number]} />
        <Because given={given} />
      </>
    ),
  };
}

/** Only a coordinator does this, with a point that a thread offers. It goes on then. */
function askedAbout(given: Given, known: Known): Said | null {
  const number = numberIn(given, "point");
  const question = textIn(given, "question");
  if (number === null || question === null) return null;
  const against = numberIn(given, "against");
  return {
    title: `The agent left ${sayPoint(number, known)} to a person`,
    body: (
      <>
        <OfProject numbers={[number]} />
        <p className="because">{showHidden(question)}</p>
        {against !== null && (
          <p className="because">
            It speaks against: <TextOfPoint number={against} known={known} />
          </p>
        )}
        {given.against_instructions === true && (
          <p className="because">It speaks against the instructions of the project.</p>
        )}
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
        <WordsOf point={point} known={known} />
        <Because given={given} />
      </>
    ),
  };
}

function sayList(given: Given, { inConsole }: Known): string {
  const kind = kindIn(given);
  // The memory of its thread holds the notes of the coordinator and nothing else.
  if (inConsole && textIn(given, "level") === "thread") return "its notes";
  const what = kind === null ? "points" : KINDS[kind].many;
  switch (textIn(given, "level")) {
    case "own":
      return `its own ${what}`;
    case "tree":
      return `the ${what} of the agents above it`;
    case "thread":
      return `the ${what} of its thread`;
    case "offered":
      return `the ${what} that threads offer to its project`;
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

/** Points of the project. They are loaded, since the run does not hold them. */
function OfProject({ numbers }: { numbers: number[] }) {
  return (
    <ul className="given">
      {numbers.map((number) => (
        <OneOfProject key={number} number={number} />
      ))}
    </ul>
  );
}

function OneOfProject({ number }: { number: number }) {
  const { data: point } = usePoint(number);
  if (point === null) return <li>{`Point ${String(number)}`}</li>;
  return (
    <OnePoint kind={point.kind} text={point.text} about={<LinkToPoint point={point} />} />
  );
}

/** Points of the run. Of those that are not there any more it says how many they are. */
function OfRun({ points, known }: { points: (Point | undefined)[]; known: Known }) {
  const there = points.filter((point) => point !== undefined);
  const gone = known.isWhole ? points.length - there.length : 0;
  return (
    <>
      {there.length > 0 && (
        <ul className="given">
          {there.map((point) => (
            <OnePoint key={point.id} kind={point.kind} text={point.text} />
          ))}
        </ul>
      )}
      {gone > 0 && <Removed>{sayGone(gone, points.length)}</Removed>}
    </>
  );
}

function sayGone(gone: number, all: number): string {
  if (gone === all) return all === 1 ? "The point was" : "They were";
  return `${String(gone)} of them ${gone === 1 ? "was" : "were"}`;
}

/** The words of a point of the run. While the run goes on they can still be on their way. */
function WordsOf({ point, known }: { point: Point | undefined; known: Known }) {
  if (point !== undefined) return <Quoted text={point.text} />;
  return known.isWhole && <Removed>The point was</Removed>;
}

/** Stands in the place of words that a clearing of the archive took away. */
function Removed({ children }: { children: string }) {
  return <p className="because">{children} removed from the archive.</p>;
}

function Quoted({ text }: { text: string }) {
  return <p className="quoted">{showHidden(text)}</p>;
}

/** A note can be long. It is folded as any long text of a run. */
function Note({ text }: { text: string }) {
  if (!isLong(text)) return <Quoted text={text} />;
  return (
    <Fold summary={withLines("The note", text)}>
      <Quoted text={text} />
    </Fold>
  );
}

/** Why the agent did it, and what a point rests on. */
function Because({ given }: { given: Given }) {
  const reason = textIn(given, "reason");
  const evidence = evidenceIn(given);
  const needed = sayWhenNeeded(textIn(given, "line"));
  return (
    <>
      {needed !== undefined && <p className="because">{needed}</p>}
      {reason !== null && <p className="because">{showHidden(reason)}</p>}
      {evidence.length > 0 && (
        <p className="because">
          It rests on <RestsOn evidence={evidence} />.
        </p>
      )}
    </>
  );
}
