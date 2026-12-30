import type { ServerState } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import "../blocks/card.css";
import { Chip } from "../blocks/Chip";
import { Time } from "./Time";

/** How the server stands. It names no key, no address and no path. */
export function StandingOfServer({ state }: { state: ServerState }) {
  const { database_revision: revision, newest_revision: newest } = state;
  return (
    <div className="card pad">
      <Facts stacks>
        <Fact name="Database">
          {revision === newest ? (
            <>
              <Chip look="ok">current</Chip> Its tables have the revision that this server
              needs, <code>{newest}</code>.
            </>
          ) : (
            <>
              <Chip look="bad">not current</Chip>{" "}
              {revision === null
                ? "Its tables have no revision."
                : <>Its tables have the revision <code>{revision}</code>.</>}{" "}
              This server needs <code>{newest}</code>.
            </>
          )}
        </Fact>
        <Fact name="NATS">
          {state.nats_answers ? (
            <>
              <Chip look="ok">answers</Chip> It carries the tasks to the workers.
            </>
          ) : (
            <>
              <Chip look="bad">does not answer</Chip> No task reaches a worker, and nothing
              comes back from one.
            </>
          )}
        </Fact>
        <Fact name="Tasks">{sayTasks(state)}</Fact>
        <Fact name="Started">
          <Time value={state.started_at} />
        </Fact>
      </Facts>
    </div>
  );
}

function sayTasks({ tasks_waiting: waiting, tasks_at_work: atWork }: ServerState): string {
  if (waiting === null || atWork === null) return "not known while NATS does not answer";
  const wait = waiting === 0 ? "none waits" : waiting === 1 ? "1 waits" : `${String(waiting)} wait`;
  const work = atWork === 0 ? "none is" : atWork === 1 ? "1 is" : `${String(atWork)} are`;
  return `${wait} for a worker, ${work} at work`;
}
