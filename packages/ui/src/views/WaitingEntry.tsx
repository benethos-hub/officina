import type { WaitingForPerson } from "../api/types";
import { projectAddress, runAddress, threadAddress } from "./address";
import { WaitingCommand, keyOf } from "./Commands";
import { Question } from "./Question";
import { Time } from "./Time";

/** What tells one entry from the others. The key empties the field for the next. */
export function nameOf(one: WaitingForPerson): string {
  const what = one.command === null ? one.question : keyOf(one.command);
  return `${one.agent_id} ${what ?? ""}`;
}

interface Props {
  one: WaitingForPerson;
  /** Who else can answer the question. */
  note?: string | undefined;
}

/** A question or a command, with the way to its run and what a person can do. */
export function WaitingEntry({ one, note }: Props) {
  return (
    <article className="card pad entry">
      <p className="meta">
        {one.project_id !== null && one.thread_id !== null && (
          <>
            <a href={projectAddress(one.project_id)}>{one.project}</a>
            <a href={threadAddress(one.thread_id)}>{one.thread}</a>
          </>
        )}
        <a href={runAddress(one.run_id)}>
          {one.place === null ? "Run" : `Run ${String(one.place)}`}
        </a>
        <span>
          since <Time value={one.since} />
        </span>
      </p>
      <p className="lead asked">{one.task}</p>
      {note !== undefined && <p className="hint">{note}</p>}
      {one.command !== null && (
        <WaitingCommand agentId={one.agent_id} name={one.agent} command={one.command} />
      )}
      {one.question !== null && (
        <Question agentId={one.agent_id} name={one.agent} question={one.question} />
      )}
    </article>
  );
}
