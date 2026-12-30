import { useState } from "react";

import type { Project, Run, Thread } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { History, NoField, Pinned, Talk } from "../blocks/History";
import { Link } from "../blocks/Link";
import { Beside, BesideRow, Columns, None, Page } from "../blocks/Page";
import { TextField } from "../blocks/TextField";
import { useProject, useRunsOfProject, useThreads } from "../live/projects";
import { enterTask, useRunsOfThread } from "../live/threads";
import { useWaitingIn } from "../live/waiting";
import { threadAddress, threadsAddress } from "./address";
import { ConsoleTurn } from "./ConsoleTurn";
import { Held } from "./Held";
import { Notes } from "./Notes";
import { ProjectHead } from "./ProjectHead";
import { isLeftOut } from "./result";
import { useSending } from "./sending";
import { ThreadChip } from "./ThreadChip";
import { ResultChip } from "./ThreadResult";
import { Unknown } from "./Unknown";
import { WaitingEntry, nameOf } from "./WaitingEntry";
import { whoHas } from "./whoHas";

/** How many runs of the console the page shows at first. */
const NEWEST = 20;

/** The console of a project: the talk with its coordinator and what needs a person. */
export function ConsoleView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const threads = useThreads(projectId);
  const console = threads?.find((one) => one.kind === "console");
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <Page>
      <ProjectHead project={project} open="console" />
      {threads !== null && console !== undefined && (
        <Known
          project={project}
          console={console}
          threads={threads.filter((one) => one.kind === "work")}
        />
      )}
    </Page>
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
  const waiting = useWaitingIn(project.id) ?? [];
  const [shown, setShown] = useState(NEWEST);
  const [text, setText] = useState("");
  const asking = new Set(waiting.map((one) => one.run_id));
  return (
    <Columns>
      <Talk>
        <History label="The talk with the coordinator">
          {runs === null && <None>The talk is loading.</None>}
          {runs?.length === 0 && (
            <None>Nothing was said yet. Tell the coordinator a goal.</None>
          )}
          {runs !== null && runs.length > shown && (
            <p className="older">
              <Button
                small
                onClick={() => {
                  setShown(shown + NEWEST);
                }}
              >
                Show older ones
              </Button>
            </p>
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
        </History>
        {waiting.length > 0 && (
          <Pinned label="Waiting for you">
            {waiting.map((one) => (
              <WaitingEntry
                key={nameOf(one)}
                one={one}
                note={whoHas(one, project, console, runs ?? [])}
              />
            ))}
          </Pinned>
        )}
        {console.held_by !== null && (
          <Pinned label="The line is held">
            <Held thread={console} runs={runs ?? []} />
          </Pinned>
        )}
        {project.archived_at == null ? (
          <ToCoordinator id={console.id} text={text} setText={setText} />
        ) : (
          <NoField>The project is archived. It takes no task.</NoField>
        )}
      </Talk>
      <Beside label="Beside the console">
        <ThreadsAside project={project} threads={threads} asking={asking} />
        <LeftOut project={project} threads={threads} />
        <Notes projectId={project.id} />
      </Beside>
    </Columns>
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

  function enter() {
    void send(async () => {
      await enterTask(id, text, true);
      setText("");
    });
  }

  return (
    <TextField
      label="To the coordinator"
      placeholder="Tell the coordinator what the project needs next."
      text={text}
      change={setText}
      send={enter}
      button="Send"
      sending={sending}
      // The limit of a text in the contract of the server.
      most={16_000}
      hint="The coordinator hands work to threads. It changes no file itself."
      failed={failed}
    />
  );
}

interface ThreadsAsideProps {
  project: Project;
  threads: Thread[];
  /** The runs with an agent that waits for a person. */
  asking: Set<string>;
}

const GROUPS = ["Waiting for you", "Working", "Open"] as const;

/** The threads that are open, those first that need a person. */
function ThreadsAside({ project, threads, asking }: ThreadsAsideProps) {
  const runs = useRunsOfProject(project.id) ?? [];
  const open = threads
    .filter((one) => one.state === "open")
    .map((thread) => {
      const own = runs.filter((run) => run.thread_id === thread.id);
      const asks = own.some((run) => asking.has(run.id));
      return { thread, own, asks, group: groupOf(own, asks) };
    });
  const closed = threads.length - open.length;
  return (
    <section aria-label="Threads at work">
      <h2>Threads at work</h2>
      {open.length === 0 && <p className="none">None is open.</p>}
      {GROUPS.map((group) => {
        const ofGroup = open.filter((one) => one.group === group);
        if (ofGroup.length === 0) return null;
        return (
          <div key={group} role="group" aria-label={group}>
            <h3>{group}</h3>
            {ofGroup.map(({ thread, own, asks }) => (
              <BesideRow
                key={thread.id}
                href={threadAddress(thread.id)}
                title={thread.title}
                state={
                  <>
                    <InLine runs={own} />
                    <ThreadChip thread={thread} runs={own} asks={asks} />
                  </>
                }
              />
            ))}
          </div>
        );
      })}
      <p className="hint">
        <Link href={threadsAddress(project.id)}>All threads</Link>
        {closed > 0 && `, ${String(closed)} ${closed === 1 ? "is" : "are"} closed`}
      </p>
    </section>
  );
}

/**
 * The closed threads whose work the start of the project lacks. They stand
 * here so that a person does not take their work for lost or for brought in.
 */
function LeftOut({ project, threads }: { project: Project; threads: Thread[] }) {
  const left = threads.filter(
    (one) => one.state === "closed" && isLeftOut(one.result, project),
  );
  if (left.length === 0) return null;
  return (
    <section aria-label="Results not brought in">
      <h2>Results not brought in</h2>
      {left.map((thread) => (
        <BesideRow
          key={thread.id}
          href={threadAddress(thread.id)}
          title={thread.title}
          state={
            thread.result != null && <ResultChip result={thread.result} project={project} />
          }
        />
      ))}
      <p className="hint">
        These threads are closed. Their work is kept on their branches. New threads do not
        start with it.
      </p>
    </section>
  );
}

function groupOf(runs: Run[], asks: boolean): (typeof GROUPS)[number] {
  if (asks) return "Waiting for you";
  const works = runs.some((run) => run.state === "running" || run.state === "opened");
  return works ? "Working" : "Open";
}

function InLine({ runs }: { runs: Run[] }) {
  const inLine = runs.filter((run) => run.state === "waiting").length;
  return inLine > 0 && <Chip look="idle">{inLine} in line</Chip>;
}
