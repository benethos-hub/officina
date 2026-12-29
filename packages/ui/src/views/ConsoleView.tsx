import { useState } from "react";
import type { SubmitEvent } from "react";

import type { Project, Thread } from "../api/types";
import { useProject, useRunsOfProject, useThreads } from "../live/projects";
import { enterTask, useRunsOfThread } from "../live/threads";
import { useWaitingIn } from "../live/waiting";
import { PROJECTS, projectAddress, threadAddress } from "./address";
import { Chip } from "../blocks/Chip";
import { ConsoleTurn } from "./ConsoleTurn";
import { Held } from "./Held";
import { Notes } from "./Notes";
import { Path } from "./Path";
import { useSending } from "./sending";
import { useStayAtEnd } from "./stayAtEnd";
import { ThreadChip } from "./ThreadChip";
import { WaitingEntry, nameOf } from "./WaitingEntry";
import { whoHas } from "./whoHas";

/** How many runs of the console the page shows at first. */
const NEWEST = 20;

/** The console of a project: the talk with its coordinator and what needs a person. */
export function ConsoleView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const threads = useThreads(projectId);
  const console = threads?.find((one) => one.kind === "console");
  return (
    <section>
      {unknown && <p role="alert">The server knows no project with this id.</p>}
      {project !== null && threads !== null && console !== undefined && (
        <Known
          project={project}
          console={console}
          threads={threads.filter((one) => one.kind === "work")}
        />
      )}
    </section>
  );
}

interface KnownProps {
  project: Project;
  console: Thread;
  /** The threads in which the work is done, the newest first. */
  threads: Thread[];
}

function Known({ project, console, threads }: KnownProps) {
  const runs = useRunsOfThread(console.id);
  const waiting = useWaitingIn(project.id);
  const [shown, setShown] = useState(NEWEST);
  const [text, setText] = useState("");
  const asking = new Set(waiting?.map((one) => one.run_id));
  const talk = useStayAtEnd();
  const steps = [
    { label: "Projects", address: PROJECTS },
    { label: project.name, address: projectAddress(project.id) },
    { label: "Console" },
  ];
  return (
    <>
      <Path steps={steps} />
      <div className="head">
        <div className="grow">
          <h1>Console</h1>
          <p className="lead">
            Talk to the coordinator of {project.name}. It opens threads and hands out the
            work.
          </p>
        </div>
        <ThreadChip
          thread={console}
          runs={runs ?? []}
          asks={runs?.some((run) => asking.has(run.id)) ?? false}
        />
      </div>
      <div className="two console">
        <div ref={talk}>
          {runs === null && <p className="lead">The talk is loading.</p>}
          {runs?.length === 0 && (
            <p className="lead">Nothing was said yet. Tell the coordinator a goal.</p>
          )}
          {runs !== null && runs.length > shown && (
            <button
              type="button"
              className="older"
              onClick={() => {
                setShown(shown + NEWEST);
              }}
            >
              Show older ones
            </button>
          )}
          {runs?.slice(-shown).map((run) => (
            <ConsoleTurn
              key={run.id}
              run={run}
              threads={threads}
              asks={asking.has(run.id)}
              offer={setText}
            />
          ))}
          {waiting !== null && waiting.length > 0 && (
            <section aria-label="Waiting for you">
              <h2 className="above">Waiting for you</h2>
              {waiting.map((one) => (
                <WaitingEntry
                  key={nameOf(one)}
                  one={one}
                  note={whoHas(one, project, console, runs ?? [])}
                />
              ))}
            </section>
          )}
          {console.held_by !== null && <Held thread={console} runs={runs ?? []} />}
          <ToCoordinator id={console.id} text={text} setText={setText} />
        </div>
        <div className="stack">
          <ThreadsAside project={project} threads={threads} asking={asking} />
          <Notes projectId={project.id} />
        </div>
      </div>
    </>
  );
}

interface ToCoordinatorProps {
  id: string;
  text: string;
  setText: (text: string) => void;
}

/** The field for a text to the coordinator. A console that is held goes on with it. */
function ToCoordinator({ id, text, setText }: ToCoordinatorProps) {
  const { sending, failed, send } = useSending();

  function enter(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      await enterTask(id, text, true);
      setText("");
    });
  }

  return (
    <form className="card pad compose" onSubmit={enter}>
      <textarea
        aria-label="To the coordinator"
        placeholder="Tell the coordinator what the project needs next."
        rows={3}
        // The limit of a text in the contract of the server.
        maxLength={16_000}
        value={text}
        onChange={(changed) => {
          setText(changed.target.value);
        }}
      />
      <div className="marks">
        <span className="hint grow">
          The coordinator hands work to threads. It changes no file itself.
        </span>
        <button type="submit" disabled={sending || text.trim() === ""}>
          Send
        </button>
      </div>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}

interface ThreadsAsideProps {
  project: Project;
  threads: Thread[];
  /** The runs with an agent that waits for a person. */
  asking: Set<string>;
}

/** The threads that are open, with their state. */
function ThreadsAside({ project, threads, asking }: ThreadsAsideProps) {
  const runs = useRunsOfProject(project.id) ?? [];
  const open = threads.filter((one) => one.state === "open");
  const closed = threads.length - open.length;
  return (
    <section className="card pad" aria-label="Threads of this project">
      <h2>Threads of this project</h2>
      {open.length === 0 && <p className="lead">None is open.</p>}
      <ul className="list">
        {open.map((thread) => {
          const own = runs.filter((run) => run.thread_id === thread.id);
          const inLine = own.filter((run) => run.state === "waiting").length;
          return (
            <li key={thread.id}>
              <ThreadChip
                thread={thread}
                runs={own}
                asks={own.some((run) => asking.has(run.id))}
              />
              <a href={threadAddress(thread.id)}>{thread.title}</a>
              {inLine > 0 && <Chip look="idle">{inLine} in line</Chip>}
            </li>
          );
        })}
      </ul>
      {closed > 0 && (
        <p className="hint">
          <a href={projectAddress(project.id)}>{closed} closed</a>
        </p>
      )}
    </section>
  );
}
