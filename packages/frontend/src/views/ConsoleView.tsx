import type { Project, Thread, ThreadInPage } from "../api/types";
import { Chip } from "../blocks/Chip";
import { History, NoField, Pinned, Talk } from "../blocks/History";
import { Loading } from "../blocks/Loading";
import { Link } from "../blocks/Link";
import { LongList, useSoFar } from "../blocks/LongList";
import { Beside, BesideRow, Columns, None, Page } from "../blocks/Page";
import { TextField } from "../blocks/TextField";
import {
  useProject,
  useThreads,
  useThreadsAtWork,
  useThreadsOutside,
} from "../live/projects";
import type { ThreadsAtWork } from "../live/projects";
import { runsToFold } from "../live/compaction";
import { enterTask, useRunsOfThread } from "../live/threads";
import {
  isAsked,
  isLine,
  isOnPoints,
  isPause,
  isResult,
  useWaitingIn,
} from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { AccessTo, May, OnlyReading, useMay } from "./access";
import { outsideAddress, threadAddress, threadsAddress } from "./address";
import { ConsoleTurn } from "./ConsoleTurn";
import { FoldConsole } from "./FoldConsole";
import { useDoneLast } from "./doneLast";
import { FollowedCards } from "./FollowedCards";
import { askingRuns, hasCards, useFollowedRuns } from "./followedRuns";
import { Held } from "./Held";
import { LastAct } from "./LastAct";
import { useNextText } from "./nextText";
import { Notes } from "./Notes";
import { ProjectHead } from "./ProjectHead";
import { movesStart } from "./result";
import { useFilesIn } from "./heldFiles";
import { useSending } from "./sending";
import { StandingChip, isPaused } from "./ThreadChip";
import { ResultChip } from "./ThreadResult";
import { Unknown } from "./Unknown";
import { WaitingEntry, nameOf } from "./WaitingEntry";
import { whoHas, whoLets } from "./whoHas";

/** The console of a project: the talk with its coordinator and what needs a person. */
export function ConsoleView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  const { data: threads, unknown: noThreads } = useThreads(projectId);
  const console = threads?.find((one) => one.kind === "console");
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="console" />
        <Loading unknown={noThreads} />
        {threads !== null && console !== undefined && (
          <Known
            project={project}
            console={console}
            threads={threads.filter((one) => one.kind === "work")}
          />
        )}
      </Page>
    </AccessTo>
  );
}

interface KnownProps {
  project: Project;
  console: Thread;
  /** The threads in which the work is done, the newest first. */
  threads: Thread[];
}

function Known({ project, console, threads }: KnownProps) {
  const { data: runs, unknown } = useRunsOfThread(console.id, project.id);
  const { waiting } = useWaitingIn(project.id);
  const soFar = useSoFar({ all: runs?.length ?? null });
  const shown = runs?.slice(-soFar.most) ?? [];
  const [text, setText, addToText] = useNextText();
  const [followed, report] = useFollowedRuns();
  const asking = askingRuns(waiting.filter(isAsked), followed);
  // The line of the console itself stands above the field in any case.
  const others = waiting.filter((one) => !isLine(one) || one.thread_id !== console.id);
  const done = useDoneLast();
  const mayAct = useMay("operate");
  const toFold = runsToFold(runs ?? []);
  const own = mayAct && (others.length > 0 || done !== null);
  // The lists are for those who may act. One who only reads gets what the runs tell.
  const reads = !mayAct && hasCards(followed, mayAct);

  function noteOn(one: Waiting): string | undefined {
    const told = runs ?? [];
    // The coordinator decides on no point, ends no pause and asks for no result again.
    if (isOnPoints(one) || isPause(one) || isResult(one)) return undefined;
    if (isAsked(one)) return whoHas(one, project, console, told);
    const thread = threads.find((other) => other.id === one.thread_id);
    return whoLets(one, project, console, told, thread);
  }

  return (
    <Columns>
      <Talk>
        <History label="The talk with the coordinator">
          <Loading unknown={unknown}>{runs === null && "The talk is loading."}</Loading>
          {runs?.length === 0 && (
            <None>
              Nothing was said yet.
              {mayAct && project.archived_at == null && " Tell the coordinator a goal."}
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
                report={report}
              />
            ))}
          </LongList>
          {project.archived_at == null && toFold !== null && (
            <FoldConsole projectId={project.id} runs={toFold} />
          )}
        </History>
        {own && (
          <Pinned label="Waiting for you">
            <LastAct />
            {others.map((one) => (
              <WaitingEntry key={nameOf(one)} one={one} note={noteOn(one)} short />
            ))}
          </Pinned>
        )}
        {reads && (
          <Pinned label="Waiting">
            <FollowedCards followed={followed} runs={runs ?? []} projectId={project.id} />
          </Pinned>
        )}
        {console.held_by !== null && (
          <Pinned label="The line is held">
            <Held thread={console} runs={runs ?? []} />
          </Pinned>
        )}
        {project.archived_at == null ? (
          <May act="operate" otherwise={<OnlyReading />}>
            <ToCoordinator
              id={console.id}
              projectId={project.id}
              text={text}
              setText={setText}
            />
          </May>
        ) : (
          <NoField>The project is archived. It takes no task.</NoField>
        )}
      </Talk>
      <Beside label="Beside the console">
        <ThreadsAside project={project} threads={threads} />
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
}

const GROUPS = ["Waiting for you", "Working", "Open"] as const;

/** How many of them stand beside the talk. The page of the threads has them all. */
const MOST_AT_WORK = 10;

/** The threads in which work goes on, those first that need a person. */
function ThreadsAside({ project, threads }: ThreadsAsideProps) {
  const { data: atWork, unknown } = useThreadsAtWork(project.id, MOST_AT_WORK);
  return (
    <section aria-label="Threads at work">
      <h2>Threads at work</h2>
      <Loading unknown={unknown}>{atWork === null && "The threads are loading."}</Loading>
      {atWork !== null && <AtWork project={project} threads={threads} atWork={atWork} />}
    </section>
  );
}

function AtWork({ project, threads, atWork }: ThreadsAsideProps & { atWork: ThreadsAtWork }) {
  const shown = inGroups(atWork, threads).slice(0, MOST_AT_WORK);
  const { open, closed } = atWork.counts;
  // For a moment the counts can be older than the rows.
  const more = Math.max(
    0,
    open - shown.filter(({ thread }) => thread.state === "open").length,
  );
  return (
    <>
      {shown.length === 0 && <p className="none">None is open.</p>}
      {GROUPS.map((group) => {
        const ofGroup = shown.filter((one) => one.group === group);
        if (ofGroup.length === 0) return null;
        return (
          <div key={group} role="group" aria-label={group}>
            <h3>{group}</h3>
            {ofGroup.map(({ thread }) => (
              <BesideRow
                key={thread.id}
                href={threadAddress(thread.id)}
                title={thread.title}
                state={
                  <>
                    {thread.in_line > 0 && <Chip look="idle">{thread.in_line} in line</Chip>}
                    {group === "Working" && isOnItsWay(thread) ? (
                      <ResultChip thread={thread} project={project} left />
                    ) : (
                      <StandingChip
                        thread={thread}
                        standing={thread.standing}
                        paused={isPaused(thread)}
                      />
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
    </>
  );
}

interface InGroup {
  group: (typeof GROUPS)[number];
  thread: Thread & Pick<ThreadInPage, "standing" | "in_line">;
}

/** The threads in the order of the groups, each one in the first group that it fits. */
function inGroups({ waiting, working, open }: ThreadsAtWork, threads: Thread[]): InGroup[] {
  // The result of a closed thread can wait for its turn. Then no run of it works yet.
  const onTheirWay = threads
    .filter(isOnItsWay)
    .map((thread) => ({ ...thread, standing: "closed" as const, in_line: 0 }));
  const every: InGroup[] = [
    ...waiting.map((thread) => ({ group: GROUPS[0], thread })),
    ...[...working, ...onTheirWay].map((thread) => ({ group: GROUPS[1], thread })),
    ...open.map((thread) => ({ group: GROUPS[2], thread })),
  ];
  const first = new Map<string, InGroup>();
  for (const one of every) {
    if (!first.has(one.thread.id)) first.set(one.thread.id, one);
  }
  return [...first.values()];
}

/** Whether an agent brings the result of a closed thread in, or does so next. */
function isOnItsWay({ state, result }: Thread): boolean {
  return state === "closed" && (result?.state === "joining" || result?.state === "requesting");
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
