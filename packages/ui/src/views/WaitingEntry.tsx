import type { WaitingForPerson } from "../api/types";
import type { Step } from "../blocks/PageHead";
import { projectAddress, runAddress, threadAddress } from "./address";
import { WaitingCommand, keyOf } from "./Commands";
import { Question } from "./Question";
import { Time } from "./Time";

/** What tells one entry from the others. The key empties the field for the next. */
export function nameOf(one: WaitingForPerson): string {
  const what = one.command === null ? one.question : keyOf(one.command);
  return `${one.agent_id} ${what ?? ""}`;
}

/** The most characters of a task in the way to its run. */
const MOST = 60;

/** A run without a thread is known by its task alone. */
function sayRun(one: WaitingForPerson): string {
  if (one.place !== null) return `Run ${String(one.place)}`;
  const [line = ""] = one.task.split("\n");
  return `Run: ${line.length > MOST ? `${line.slice(0, MOST)}...` : line}`;
}

/** The way to what waits: its project, its thread and its run. */
function wayTo(one: WaitingForPerson): Step[] {
  const run = { label: sayRun(one), address: runAddress(one.run_id) };
  if (one.project_id === null || one.thread_id === null) return [run];
  return [
    { label: one.project ?? "", address: projectAddress(one.project_id) },
    { label: one.thread ?? "", address: threadAddress(one.thread_id) },
    run,
  ];
}

interface Props {
  one: WaitingForPerson;
  /** Who else can answer the question. */
  note?: string | undefined;
}

/** A question or a command, with the way to its run and what a person can do. */
export function WaitingEntry({ one, note }: Props) {
  const asked = {
    way: wayTo(one),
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
    <Question agentId={one.agent_id} name={one.agent} question={one.question} {...asked} />
  );
}
