import type { Project, Run, Thread } from "../api/types";
import { Chip } from "../blocks/Chip";
import { History, NoField, Pinned, Talk } from "../blocks/History";
import { Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { Beside, BesideRow, Columns, None, Page } from "../blocks/Page";
import { TextField } from "../blocks/TextField";
import {
  useProject,
  useRunsOfProject,
  useThreads,
  useThreadsOutside,
} from "../live/projects";
import { canFold } from "../live/compaction";
import { enterTask, useRunsOfThread } from "../live/threads";
import { isAsked, isLine, isOnPoints, useWaitingIn } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { outsideAddress, threadAddress, threadsAddress } from "./address";
import { ConsoleTurn } from "./ConsoleTurn";
import { FoldConsole } from "./FoldConsole";
import { useDoneLast } from "./doneLast";
import { Held } from "./Held";
import { LastAct } from "./LastAct";
import { useNextText } from "./nextText";
import { Notes } from "./Notes";
import { ProjectHead } from "./ProjectHead";
import { movesStart } from "./result";
import { useFilesIn } from "./heldFiles";
import { useSending } from "./sending";
import { ThreadChip } from "./ThreadChip";
import { ResultChip } from "./ThreadResult";
import { Unknown } from "./Unknown";
import { WaitingEntry, nameOf } from "./WaitingEntry";
import { whoHas, whoLets } from "./whoHas";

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
  const runs = useRunsOfThread(console.id, project.id);
  const { waiting } = useWaitingIn(project.id);
  const soFar = useSoFar({ all: runs?.length ?? null });
  const shown = runs?.slice(-soFar.most) ?? [];
  const [text, setText, addToText] = useNextText();
  const asking = new Set(waiting.filter(isAsked).map((one) => one.run_id));
  // The line of the console itself stands above the field in any case.
  const others = waiting.filter((one) => !isLine(one) || one.thread_id !== console.id);
  const done = useDoneLast();

  function noteOn(one: Waiting): string | undefined {
    const told = runs ?? [];
    // No run waits for a point, and the coordinator does not decide on it.
    if (isOnPoints(one)) return undefined;
    if (isAsked(one)) return whoHas(one, project, console, told);
    const thread = threads.find((other) => other.id === one.thread_id);
    return whoLets(one, project, console, told, thread);
  }

  return (
    <Columns>
      <Talk>
        <History label="The talk with the coordinator">
          {runs === null && <None>The talk is loading.</None>}
          {runs?.length === 0 && (
            <None>
              Nothing was said yet.
              {project.archived_at == null && " Tell the coordinator a goal."}
            </None>
          )}
          <LongList soFar={soFar} shown={shown.length} of={runs?.length ?? 0} upwards>
            {shown.map((run) => (
              <ConsoleTurn
                key={run.id}
                run={run}
                project={project}
                threads={threads}
                asks={asking.has(run.id)}
                offer={project.archived_at == null ? addToText : undefined}
              />
            ))}
          </LongList>
          {project.archived_at == null && canFold(runs ?? []) && (
            <FoldConsole projectId={project.id} />
          )}
        </History>
        {(others.length > 0 || done !== null) && (
          <Pinned label="Waiting for you">
            <LastAct />
            {others.map((one) => (
              <WaitingEntry key={nameOf(one)} one={one} note={noteOn(one)} short />
            ))}
          </Pinned>
        )}
        {console.held_by !== null && (
          <Pinned label="The line is held">
            <Held thread={console} runs={runs ?? []} />
          </Pinned>
        )}
        {project.archived_at == null ? (
          <ToCoordinator
            id={console.id}
            projectId={project.id}
            text={text}
            setText={setText}
          />
        ) : (
          <NoField>The project is archived. It takes no task.</NoField>
        )}
      </Talk>
      <Beside label="Beside the console">
        <ThreadsAside
          project={project}
          threads={threads}
          asking={asking}
          held={new Set(waiting.filter(isLine).map((one) => one.thread_id))}
        />
        {movesStart(project) && <LeftOut project={project} />}
        <Notes project={project} />
      </Beside>
    </Columns>
  );
}

interface ToCoordinatorProps {
  id: string;
  projectId: string;
  text: string;
  setText: (text: string) => void;
}

/** The field for a text to the coordinator. A console that is held goes on with it. */
function ToCoordinator({ id, projectId, text, setText }: ToCoordinatorProps) {
  const { sending, failed, send } = useSending();
  const files = useFilesIn(projectId);

  function enter() {
    void send(async () => {
      await enterTask(id, text, true, files.ids);
      setText("");
      files.sent();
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
      hint={`The coordinator hands work to threads.${files.about === undefined ? "" : ` ${files.about}`}`}
      failed={failed}
      files={files.field}
    />
  );
}

interface ThreadsAsideProps {
  project: Project;
  threads: Thread[];
  /** The runs with an agent that waits for a person. */
  asking: Set<string>;
  /** The threads that hold runs up until somebody lets their line go on. */
  held: Set<string>;
}

const GROUPS = ["Waiting for you", "Working", "Open"] as const;

/** How many of them stand beside the talk. The page of the threads has them all. */
const MOST_AT_WORK = 10;

/** The threads in which work goes on, those first that need a person. */
function ThreadsAside({ project, threads, asking, held }: ThreadsAsideProps) {
  const runs = useRunsOfProject(project.id) ?? [];
  const listed = threads
    // A thread can be closed while an agent still works on its result, or while a
    // task waits in its line.
    .filter(
      (one) =>
        one.state === "open" ||
        one.result?.state === "joining" ||
        one.result?.state === "requesting" ||
        held.has(one.id),
    )
    .map((thread) => {
      const own = runs.filter((run) => run.thread_id === thread.id);
      const asks = own.some((run) => asking.has(run.id));
      const waits = asks || held.has(thread.id);
      return { thread, own, asks, waits, group: groupOf(thread, own, waits) };
    });
  const inOrder = GROUPS.flatMap((group) => listed.filter((one) => one.group === group));
  const shown = inOrder.slice(0, MOST_AT_WORK);
  const others = inOrder.slice(MOST_AT_WORK);
  const more = others.filter(({ thread }) => thread.state === "open").length;
  const closed = threads.filter((one) => one.state === "closed").length;
  return (
    <section aria-label="Threads at work">
      <h2>Threads at work</h2>
      {listed.length === 0 && <p className="none">None is open.</p>}
      {GROUPS.map((group) => {
        const ofGroup = shown.filter((one) => one.group === group);
        if (ofGroup.length === 0) return null;
        return (
          <div key={group} role="group" aria-label={group}>
            <h3>{group}</h3>
            {ofGroup.map(({ thread, own, asks, waits }) => (
              <BesideRow
                key={thread.id}
                href={threadAddress(thread.id)}
                title={thread.title}
                state={
                  <>
                    <InLine runs={own} />
                    {thread.state === "closed" && !waits ? (
                      <ResultChip thread={thread} project={project} left />
                    ) : (
                      <ThreadChip thread={thread} runs={own} asks={asks} />
                    )}
                  </>
                }
              />
            ))}
          </div>
        );
      })}
      <p className="hint">
        {/* The page of the threads begins with the open ones. */}
        <Link href={threadsAddress(project.id)}>
          {more === 0 ? "All threads" : `${String(more)} more ${areOrIs(more)} open`}
        </Link>
        {closed > 0 && `, ${String(closed)} ${areOrIs(closed)} closed`}
      </p>
    </section>
  );
}

function areOrIs(count: number): string {
  return count === 1 ? "is" : "are";
}

/** How many of them stand beside the talk. The list of threads has them all. */
const MOST_OUTSIDE = 5;

/**
 * The threads whose work the server did not bring into the start of the project.
 * They stand here so that a person does not take their work for lost or for brought
 * in. A person can have brought it in by hand, so nothing is said about new threads.
 */
function LeftOut({ project }: { project: Project }) {
  const page = useThreadsOutside(project.id, MOST_OUTSIDE);
  if (page === null || page.threads.length === 0) return null;
  const every = page.by_state.outside;
  return (
    <section aria-label="Results not brought in">
      <h2>Results not brought in</h2>
      {page.threads.map((thread) => (
        <BesideRow
          key={thread.id}
          href={threadAddress(thread.id)}
          title={thread.title}
          state={<ResultChip thread={thread} project={project} left />}
        />
      ))}
      {every > page.threads.length && (
        <p className="hint">
          <Link href={outsideAddress(project.id)}>Show all {every}</Link>
        </p>
      )}
      <p className="hint">
        The server did not bring their work into the start of the project. It is kept on
        their branches.
      </p>
    </section>
  );
}

function groupOf(thread: Thread, runs: Run[], waits: boolean): (typeof GROUPS)[number] {
  if (waits) return "Waiting for you";
  const works = runs.some((run) => run.state === "running" || run.state === "opened");
  return works || thread.state === "closed" ? "Working" : "Open";
}

function InLine({ runs }: { runs: Run[] }) {
  const inLine = runs.filter((run) => run.state === "waiting").length;
  return inLine > 0 && <Chip look="idle">{inLine} in line</Chip>;
}
