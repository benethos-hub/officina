import { Fragment } from "react";
import type { ReactNode } from "react";

import type { Ability, Missing, SeenWorker, ServerState } from "../api/types";
import "../blocks/card.css";
import { Link } from "../blocks/Link";
import { Entry, Rows } from "../blocks/Rows";
import { projectAddress } from "./address";
import { Time } from "./Time";
import "./turn.css";

/** What a worker does with an ability, in words. Its models stand in a list of their own. */
const CAN: Record<Exclude<Ability, "model">, string> = {
  search: "searches the web",
  commands: "runs commands",
  disk: "reaches the files of projects on a disk",
  repository: "has a folder for repositories",
  folder: "has a folder for the folders that projects name",
};

/** The workers that gave a sign of late, and what a project or a type needs of them in vain. */
export function WorkersOfServer({ state }: { state: ServerState }) {
  const { workers, missing } = state;
  return (
    <>
      {workers.length === 0 ? (
        <div className="card pad dashed">
          <p role="status">No worker is there. {sayWaiting(state.tasks_waiting)}</p>
        </div>
      ) : (
        <>
          {missing !== null && missing.length > 0 && (
            <div className="note" role="note" aria-label="What no worker can do">
              {missing.map((one, at) => (
                <p key={at}>
                  <Lack one={one} />
                </p>
              ))}
            </div>
          )}
          <Rows label="Workers">
            {workers.map((worker) => (
              <OneWorker key={worker.id} worker={worker} />
            ))}
          </Rows>
        </>
      )}
      <p className="hint">
        {missing === null && "The server started a moment ago. It does not say yet what is missing. "}
        A worker gives a sign every 30 seconds. After 90 seconds without one it leaves this
        list.
      </p>
    </>
  );
}

function OneWorker({ worker }: { worker: SeenWorker }) {
  const { models } = worker;
  const can = worker.can.filter((one) => one !== "model");
  return (
    <Entry
      title={<b>Worker {worker.id}</b>}
      about={
        <>
          {can.length === 0
            ? "It runs agents that need none of the things below."
            : `It ${listed(can.map((one) => CAN[one]))}.`}
          <br />
          {models.length === 0
            ? "It names no model."
            : `${models.length === 1 ? "Model" : "Models"} ${listed(models)}.`}
        </>
      }
      when={
        <>
          last sign <Time value={worker.last_seen_at} />
        </>
      }
    />
  );
}

/** What is missing, as a sentence. */
const LACKS: Record<Ability, (name: string) => string> = {
  search: () => "No worker searches the web.",
  commands: () => "No worker runs commands.",
  disk: () => "No worker reaches the files of projects on a disk.",
  repository: (name) => `No worker has the repository ${name}.`,
  folder: (name) => `No worker has the folder ${name}.`,
  model: (name) => `No worker has the model ${name}.`,
};

/** One thing that no worker has, and who needs it. */
function Lack({ one }: { one: Missing }) {
  const { types, projects } = one;
  const needing: ReactNode[] = [
    ...(types.length === 0
      ? []
      : [`the ${types.length === 1 ? "type" : "types"} ${listed(types)}`]),
    ...projects.map((project) => (
      <Fragment key={project.id}>
        the project <Link href={projectAddress(project.id)}>{project.name}</Link>
      </Fragment>
    )),
  ];
  return (
    <>
      {LACKS[one.ability](one.name ?? "")}
      {needing.length > 0 && " It is needed by "}
      {needing.map((who, at) => (
        <Fragment key={at}>
          {at > 0 && (at === needing.length - 1 ? " and " : ", ")}
          {who}
        </Fragment>
      ))}
      {needing.length > 0 && "."}
    </>
  );
}

function sayWaiting(waiting: number | null): string {
  if (waiting === null || waiting === 0) return "A task that is entered waits until one is started.";
  return waiting === 1
    ? "1 task waits for one. It begins when a worker is started."
    : `${String(waiting)} tasks wait for one. They begin when a worker is started.`;
}

/** Words side by side, with "and" before the last one. */
function listed(words: string[]): string {
  const last = words.at(-1) ?? "";
  return words.length < 2 ? last : `${words.slice(0, -1).join(", ")} and ${last}`;
}
