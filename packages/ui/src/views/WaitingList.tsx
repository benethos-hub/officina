import type { WaitingForPerson } from "../api/types";
import { useWaiting } from "../live/waiting";
import { projectAddress, runAddress, threadAddress } from "./address";
import { WaitingCommand, keyOf } from "./Commands";
import { Question } from "./Question";
import { Time } from "./Time";

/** The questions and the commands of all runs that need a person. */
export function WaitingList() {
  const waiting = useWaiting();
  return (
    <section>
      <div className="head">
        <div className="grow">
          <h1>Waiting for you</h1>
          <p className="lead">
            Commands that the check is unsure about, and questions of the agents. The
            oldest come first.
          </p>
        </div>
      </div>
      {waiting === null && <p className="lead">The list is loading.</p>}
      {waiting?.length === 0 && <p className="lead">Nothing waits for you.</p>}
      {waiting?.map((one) => <Entry key={nameOf(one)} one={one} />)}
    </section>
  );
}

/** What tells one entry from the others. The key empties the field for the next. */
function nameOf(one: WaitingForPerson): string {
  const what = one.command === null ? one.question : keyOf(one.command);
  return `${one.agent_id} ${what ?? ""}`;
}

function Entry({ one }: { one: WaitingForPerson }) {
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
      {one.command !== null && (
        <WaitingCommand agentId={one.agent_id} name={one.agent} command={one.command} />
      )}
      {one.question !== null && (
        <Question agentId={one.agent_id} name={one.agent} question={one.question} />
      )}
    </article>
  );
}
