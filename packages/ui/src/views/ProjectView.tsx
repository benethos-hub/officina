import { useState } from "react";
import type { SubmitEvent } from "react";

import type { Project, Run, Thread } from "../api/types";
import {
  changeProject,
  MAX_INSTRUCTIONS,
  openThread,
  useProject,
  useRunsOfProject,
  useThreads,
} from "../live/projects";
import { useWaiting } from "../live/waiting";
import { OVERVIEW, projectAddress, threadAddress } from "./address";
import { Credential } from "./Credential";
import { Path } from "./Path";
import { Settings } from "./Settings";
import { useSending } from "./sending";
import { startsAt } from "./startsAt";
import { ThreadChip } from "./ThreadChip";
import { Time } from "./Time";

/** One project with its threads, its instructions and its repository. */
export function ProjectView({ id }: { id: string }) {
  const { data: project, unknown } = useProject(id);
  const [opening, setOpening] = useState(false);
  const steps = [
    { label: "Projects", address: OVERVIEW },
    { label: project?.name ?? "Project" },
  ];
  return (
    <section>
      <Path steps={steps} />
      {unknown && <p role="alert">The server knows no project with this id.</p>}
      {project !== null && (
        <>
          <div className="head">
            <div className="grow">
              <h1>{project.name}</h1>
              {project.description !== "" && (
                <p className="lead">{project.description}</p>
              )}
            </div>
            <a className="button" href={projectAddress(id)}>
              Open the console
            </a>
            <button
              type="button"
              aria-expanded={opening}
              onClick={() => {
                setOpening(!opening);
              }}
            >
              New thread
            </button>
          </div>
          {opening && <OpenThread projectId={id} />}
          <div className="two">
            <ThreadList projectId={id} />
            <div className="stack">
              <Instructions key={project.instructions} project={project} />
              <Settings project={project} />
              <Repository project={project} />
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function ThreadList({ projectId }: { projectId: string }) {
  const every = useThreads(projectId);
  const runs = useRunsOfProject(projectId) ?? [];
  const waiting = useWaiting() ?? [];
  if (every === null) return <p className="lead">The threads are loading.</p>;
  // The console has a page of its own.
  const threads = every.filter((thread) => thread.kind === "work");
  if (threads.length === 0) {
    return (
      <p className="lead">
        There is no thread yet. A thread holds runs that build on each other.
      </p>
    );
  }
  return (
    <ul className="card rows threads">
      {threads.map((thread) => {
        const own = runs.filter((run) => run.thread_id === thread.id);
        return (
          <li key={thread.id}>
            <a href={threadAddress(thread.id)}>
              <span>
                <span className="title">{thread.title}</span>
                <LastRun runs={own} />
              </span>
              <ThreadChip
                thread={thread}
                runs={own}
                asks={waiting.some((one) => one.thread_id === thread.id)}
              />
              <Branch thread={thread} runs={own} />
            </a>
          </li>
        );
      })}
    </ul>
  );
}

/** `runs` are those of one thread, the newest first. */
function LastRun({ runs }: { runs: Run[] }) {
  const [last] = runs;
  if (last === undefined) return <span className="meta">No run yet</span>;
  const inLine = runs.filter((run) => run.state === "waiting").length;
  return (
    <span className="meta">
      <span>{runs.length === 1 ? "1 run" : `${String(runs.length)} runs`}</span>
      {inLine > 0 && <span>{inLine} in line</span>}
      <span>
        last one entered <Time value={last.opened_at} />
      </span>
    </span>
  );
}

/** The branch of the thread, or the one that its last run left. */
function Branch({ thread, runs }: { thread: Thread; runs: Run[] }) {
  const branch = thread.branch ?? runs.find((run) => run.branch !== null)?.branch;
  if (branch === undefined || branch === null) return null;
  return <code className="branch">{branch}</code>;
}

/** The field to open a thread. The page of the thread opens. */
function OpenThread({ projectId }: { projectId: string }) {
  const [title, setTitle] = useState("");
  const { sending, failed, send } = useSending();

  function open(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      const thread = await openThread(projectId, title);
      window.location.hash = threadAddress(thread.id);
    });
  }

  return (
    <form className="card pad form" onSubmit={open}>
      <label htmlFor="title">Title of the thread</label>
      <input
        id="title"
        className="wide"
        maxLength={200}
        value={title}
        onChange={(changed) => {
          setTitle(changed.target.value);
        }}
      />
      <button type="submit" disabled={sending || title.trim() === ""}>
        Open the thread
      </button>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}

/** What every agent of the project is told, with a way to change it. */
function Instructions({ project }: { project: Project }) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

  function keep(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      await changeProject(project.id, { instructions: draft ?? "" });
      setDraft(null);
    });
  }

  return (
    <div className="card pad">
      <h2>Instructions</h2>
      {draft === null ? (
        <>
          {project.instructions === "" ? (
            <p className="lead">None yet.</p>
          ) : (
            <p className="quoted">{project.instructions}</p>
          )}
          <button
            type="button"
            onClick={() => {
              setDraft(project.instructions);
            }}
          >
            Edit
          </button>
        </>
      ) : (
        <form className="form" onSubmit={keep}>
          <textarea
            aria-label="Instructions"
            rows={10}
            maxLength={MAX_INSTRUCTIONS}
            value={draft}
            onChange={(changed) => {
              setDraft(changed.target.value);
            }}
          />
          <span className="marks">
            <button type="submit" disabled={sending}>
              Keep
            </button>
            <button
              type="button"
              onClick={() => {
                setDraft(null);
              }}
            >
              Cancel
            </button>
          </span>
          {failed !== null && <p role="alert">{failed}</p>}
        </form>
      )}
      <p className="hint">Every agent of this project gets them.</p>
    </div>
  );
}

function Repository({ project }: { project: Project }) {
  // A server of an earlier version says nothing about a remote.
  const remote = project.remote ?? "";
  return (
    <div className="card pad">
      <h2>Repository</h2>
      {project.repository === null ? (
        <p className="lead">None. The agents work on text alone.</p>
      ) : (
        <dl>
          <dt>Name</dt>
          <dd>
            <code className="branch">{project.repository}</code>
          </dd>
          <dt>Threads start at</dt>
          <dd>
            {project.start_branch === null ? (
              startsAt(remote)
            ) : (
              <code className="branch">{project.start_branch}</code>
            )}
          </dd>
          <dt>Branches</dt>
          <dd>
            {project.lasting_branches
              ? "each thread has one with a lasting name"
              : "each run leaves its own"}
          </dd>
          {remote !== "" && (
            <>
              <dt>Remote</dt>
              <dd>
                <code className="branch">{remote}</code>
              </dd>
              <dt>Credential</dt>
              <dd>{project.has_credential ? "stored" : "none"}</dd>
            </>
          )}
        </dl>
      )}
      {remote !== "" && <Credential key={remote} project={project} />}
    </div>
  );
}
