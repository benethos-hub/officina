import { useState } from "react";

import type { RunOfThread, Thread } from "../api/types";
import { useProject } from "../live/projects";
import { closeThread, letLineGoOn, useRunsOfThread, useThread } from "../live/threads";
import { useWaiting } from "../live/waiting";
import { PROJECTS, projectAddress } from "./address";
import { Commit } from "./Commit";
import { NextTask } from "./NextTask";
import { Path } from "./Path";
import { useSending } from "./sending";
import { ThreadChip } from "./ThreadChip";
import { Turn } from "./Turn";

/** One thread: its runs in their order and a field for the next task. */
export function ThreadView({ id }: { id: string }) {
  const { data: thread, unknown } = useThread(id);
  return (
    <section>
      {unknown && <p role="alert">The server knows no thread with this id.</p>}
      {thread !== null && <Known thread={thread} />}
    </section>
  );
}

function Known({ thread }: { thread: Thread }) {
  const { data: project } = useProject(thread.project_id);
  const runs = useRunsOfThread(thread.id);
  const asking = new Set(useWaiting()?.map((one) => one.run_id));
  const [task, setTask] = useState("");
  const steps = [
    { label: "Projects", address: PROJECTS },
    { label: project?.name ?? "Project", address: projectAddress(thread.project_id) },
    { label: thread.title },
  ];
  return (
    <>
      <Path steps={steps} />
      <div className="head">
        <div className="grow">
          <h1>{thread.title}</h1>
        </div>
        <ThreadChip
          thread={thread}
          runs={runs ?? []}
          asks={runs?.some((run) => asking.has(run.id)) ?? false}
        />
        {thread.state === "open" && <CloseThread id={thread.id} />}
      </div>
      <div className="two">
        <div>
          {runs === null && <p className="lead">The runs are loading.</p>}
          {runs?.map((run) => (
            <Turn key={run.id} run={run} asks={asking.has(run.id)} offer={setTask} />
          ))}
          {thread.held_by !== null && <Held thread={thread} runs={runs ?? []} />}
          {thread.state === "open" ? (
            <NextTask thread={thread} task={task} setTask={setTask} />
          ) : (
            <p className="lead">The thread is closed. It takes no more tasks.</p>
          )}
        </div>
        <div className="stack">
          {project !== null && project.repository === null && (
            <p className="lead">The agents of this thread work on text alone.</p>
          )}
          {project !== null && project.repository !== null && (
            <>
              <Work thread={thread} runs={runs ?? []} />
              {runs?.some((run) => run.branch !== null) && (
                <p className="note">
                  Nothing is pushed. Fetch the branch from the repository to look at the
                  work.
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}

function CloseThread({ id }: { id: string }) {
  const { sending, failed, send } = useSending();
  return (
    <>
      <button
        type="button"
        disabled={sending}
        onClick={() => void send(() => closeThread(id))}
      >
        Close the thread
      </button>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}

/** Says which run holds the line, and lets it go on. */
function Held({ thread, runs }: { thread: Thread; runs: RunOfThread[] }) {
  const { sending, failed, send } = useSending();
  const holding = runs.find((run) => run.id === thread.held_by);
  const waiting = runs.filter((run) => run.state === "waiting").length;
  return (
    <div className="note held">
      <p>
        {holding !== undefined &&
          `Run ${String(holding.place)} ${holding.state === "failed" ? "failed" : "was stopped"}. `}
        The line is held until you let it go on.
        {waiting > 0 && ` ${String(waiting)} in line.`}
      </p>
      <button
        type="button"
        disabled={sending}
        onClick={() => void send(() => letLineGoOn(thread.id))}
      >
        Let the line go on
      </button>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}

/** Where the work of the thread stands in the repository. */
function Work({ thread, runs }: { thread: Thread; runs: RunOfThread[] }) {
  const last = runs.findLast((run) => run.branch !== null);
  const branch = thread.branch ?? last?.branch;
  const first = runs.find((run) => run.start_commit !== null);
  return (
    <div className="card pad">
      <h2>Thread</h2>
      <dl>
        <dt>Branch</dt>
        <dd>
          {branch === undefined || branch === null ? (
            "none yet"
          ) : (
            <code className="branch">{branch}</code>
          )}
        </dd>
        {last !== undefined && last.commit !== null && (
          <>
            <dt>Last commit</dt>
            <dd>
              <Commit name={last.commit} />
            </dd>
          </>
        )}
        {first !== undefined && first.start_commit !== null && (
          <>
            <dt>Started at</dt>
            <dd>
              {first.start_branch !== null && (
                <code className="branch">{first.start_branch}</code>
              )}{" "}
              <Commit name={first.start_commit} />
            </dd>
          </>
        )}
      </dl>
    </div>
  );
}
