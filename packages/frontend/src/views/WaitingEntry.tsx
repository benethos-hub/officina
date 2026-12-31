import type { WaitingForPerson } from "../api/types";
import type { Step } from "../blocks/PageHead";
import { isLine, isOnPoints } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { projectAddress, runAddress, threadAddress } from "./address";
import { WaitingCommand, keyOf } from "./Commands";
import { HeldEntry } from "./Held";
import { OnPoints } from "./OnPoints";
import { Question } from "./Question";
import { shortOf } from "./short";
import { Time } from "./Time";

/** What tells one entry from the others. The key empties the field for the next. */
export function nameOf(one: Waiting): string {
  if (isLine(one)) return `${one.thread_id} ${one.held_by}`;
  if (isOnPoints(one)) {
    // The points of a thread are one question. Its verdicts stay when a point is gone.
    const asked = one.question === null ? "all" : String(one.points[0]?.id);
    return `points ${one.project_id} ${one.thread_id ?? ""} ${asked}`;
  }
  const what = one.command === null ? one.question : keyOf(one.command);
  return `${one.agent_id} ${what ?? ""}`;
}

/** A run without a thread is known by its task alone. */
function sayRun(one: WaitingForPerson): string {
  return one.place === null ? `Run: ${shortOf(one.task)}` : `Run ${String(one.place)}`;
}

/** The way to what waits: its project, its thread and its run. */
function wayTo(one: WaitingForPerson, from: From): Step[] | undefined {
  if (from === "run") return undefined;
  const run = { label: sayRun(one), address: runAddress(one.run_id) };
  if (from === "thread" || one.project_id === null || one.thread_id === null) return [run];
  return [
    { label: one.project ?? "", address: projectAddress(one.project_id) },
    { label: one.thread ?? "", address: threadAddress(one.thread_id) },
    run,
  ];
}

/** The page that shows the entry. The way begins below it. */
type From = "all" | "thread" | "run";

interface Props {
  one: Waiting;
  /** Who else can answer the question or let the line go on. */
  note?: string | undefined;
  from?: From;
  /** For a low place, as above a text field. Reasons are folded. */
  short?: boolean;
}

/** One thing that waits, with the way to it and what a person can do. */
export function WaitingEntry({ one, note, from = "all", short = false }: Props) {
  if (isLine(one)) return <HeldEntry line={one} note={note} />;
  if (isOnPoints(one)) return <OnPoints question={one} short={short} />;
  const asked = {
    way: wayTo(one, from),
    since: (
      <>
        {one.agent} asks, since <Time value={one.since} />
      </>
    ),
    note,
  };
  if (one.command !== null) {
    return (
      <WaitingCommand
        agentId={one.agent_id}
        name={one.agent}
        command={one.command}
        {...asked}
      />
    );
  }
  if (one.question === null) return null;
  return (
    <Question
      agentId={one.agent_id}
      name={one.agent}
      question={one.question}
      projectId={one.project_id}
      {...asked}
    />
  );
}
