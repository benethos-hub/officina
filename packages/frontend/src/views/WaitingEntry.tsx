import type { PausedForPerson, WaitingForPerson } from "../api/types";
import type { Step } from "../blocks/PageHead";
import { isLine, isOnPoints, isPause, isResult } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { projectAddress, runAddress, threadAddress } from "./address";
import { CheckedResult } from "./CheckedResult";
import { WaitingCommand, keyOf } from "./Commands";
import { HeldEntry } from "./Held";
import { MissingResult } from "./MissingResult";
import { OnPoints } from "./OnPoints";
import { Question } from "./Question";
import { Time } from "./Time";
import { WaitingPause } from "./WaitingPause";

/** What tells one entry from the others. The key empties the field for the next. */
export function nameOf(one: Waiting): string {
  if (isLine(one)) return `${one.thread_id} ${one.held_by}`;
  // One that is asked for and does not arrive once more is another entry.
  if (isResult(one)) return `result ${one.thread_id} ${one.since}`;
  if (isOnPoints(one)) {
    // The points of a thread are one question. Its verdicts stay when a point is gone.
    const asked = one.question === null ? "all" : String(one.points[0]?.id);
    return `points ${one.project_id} ${one.thread_id ?? ""} ${asked}`;
  }
  if (isPause(one)) return `pause ${one.agent_id} ${one.pause_reason}`;
  const what = one.command === null ? one.question : keyOf(one.command);
  return `${one.agent_id} ${what ?? ""}`;
}

/** The way to what waits: its project, its thread and its run. */
function wayTo(one: WaitingForPerson | PausedForPerson, from: From): Step[] | undefined {
  if (from === "run") return undefined;
  const run = { label: `Run ${String(one.place)}`, address: runAddress(one.run_id) };
  if (from === "thread" || one.project_id === null) return [run];
  return [
    { label: one.project ?? "", address: projectAddress(one.project_id) },
    { label: one.thread, address: threadAddress(one.thread_id) },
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
  if (isResult(one)) {
    return one.result_state === "to_confirm" ? (
      <CheckedResult one={one} atThread={from === "thread"} />
    ) : (
      <MissingResult one={one} />
    );
  }
  if (isOnPoints(one)) return <OnPoints question={one} short={short} />;
  if (isPause(one)) return <WaitingPause pause={one} way={wayTo(one, from)} />;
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
