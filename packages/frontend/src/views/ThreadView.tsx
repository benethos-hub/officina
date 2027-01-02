import { useState } from "react";
import type { ReactNode } from "react";

import type { Agent, Project, RunOfThread, Thread, WaitingForPerson } from "../api/types";
import { Loading } from "../blocks/Loading";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { Fact, Facts } from "../blocks/Card";
import { History, NoField, Pinned, Talk } from "../blocks/History";
import { HistoryMark } from "../blocks/HistoryMark";
import { LongList, useSoFar } from "../blocks/LongList";
import { Beside, BesideRow, Columns, None, Page } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { useEntriesFrom } from "../live/memory";
import { usePointsOfThread } from "../live/points";
import { useProject } from "../live/projects";
import { useRunsOfThread, useThread } from "../live/threads";
import { useAsked, usePauses, useResultToConfirm } from "../live/waiting";
import type { Waiting } from "../live/waiting";
import { AccessTo, May, OnlyReading, useMay } from "./access";
import { OVERVIEW, projectAddress, runAddress, threadsAddress } from "./address";
import { asksAPerson } from "./atWork";
import { Branch } from "./Branch";
import { useProjectOfPage } from "./chosen";
import { ClosedThread } from "./ClosedThread";
import { CloseThread } from "./CloseThread";
import { Commit } from "./Commit";
import { ConsoleView } from "./ConsoleView";
import { useFollowedRuns } from "./followedRuns";
import { Held } from "./Held";
import { NextTask } from "./NextTask";
import { useNextText } from "./nextText";
import { NoPoint } from "./NoPoint";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { PointsOfThread } from "./PointsOfThread";
import { leftWork, ownRuns } from "./result";
import { RunChip } from "./RunChip";
import { runsSince } from "./takenBefore";
import { ThreadChip } from "./ThreadChip";
import { ThreadWaiting } from "./ThreadWaiting";
import { ResultChip, ThreadResult } from "./ThreadResult";
import { Time } from "./Time";
import { Turn } from "./Turn";
import { Unknown } from "./Unknown";

interface Props {
  id: string;
  /** The number of a point that a link led to. It stands open. */
  point?: number | undefined;
}

/** The mark where a chat became this thread. What stands above it was said in the chat. */
function ChatEnded({ project, at }: { project: string; at: string }) {
  return (
    <HistoryMark title={`Here a chat became a thread of ${project}`} about={<Time value={at} />}>
      <p>
        Above this line a person talked with one agent, without a project. From here on the
        agents of the project work, with its instructions and with what it gives them.
      </p>
    </HistoryMark>
  );
}

/** One thread: its runs in their order and a field for the next task. */
export function ThreadView({ id, point }: Props) {
  const { data: thread, unknown } = useThread(id);
  const isConsole = thread?.kind === "console";
  useProjectOfPage(thread?.project_id ?? null, isConsole);
  // The console loads its project by itself.
  const { data: project } = useProject(isConsole ? null : (thread?.project_id ?? null));
  if (isConsole) return <ConsoleView projectId={thread.project_id} />;
  if (unknown) return <Unknown what="thread" />;
  if (thread === null) return null;
  return (
    <AccessTo at={project}>
      <Known thread={thread} project={project} point={point} />
    </AccessTo>
  );
}

/** Who opened the thread, unless the person who reads the page did, or nobody knows it. */
function sayOpened(thread: Thread, { first, isOther }: Persons): string | undefined {
  if (thread.opened_by === "coordinator") return "The coordinator opened it.";
  const user = thread.opened_by_user;
  return isOther(user) ? `${first(user)} opened it.` : undefined;
}

interface KnownProps {
  thread: Thread;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
  point: number | undefined;
}

function Known({ thread, project, point }: KnownProps) {
  const persons = usePersons();
  const mayAct = useMay("operate");
  const { data: runs, unknown: noRuns } = useRunsOfThread(thread.id, thread.project_id);
  const soFar = useSoFar({ all: runs?.length ?? null });
  const shown = shownRuns(runs ?? [], soFar.most);
  const { data: points, unknown: noPoints } = usePointsOfThread(thread.id);
  const { data: entries, unknown: noMemory } = useEntriesFrom(thread.project_id, thread.id);
  // Its own line, when that is held, stands on the page in any case.
  const asked = useAsked().filter((one) => one.thread_id === thread.id);
  const pauses = usePauses().filter((one) => one.thread_id === thread.id);
  const [followed, report] = useFollowedRuns();
  const asking = askingRuns(asked, followed);
  const toConfirm = useResultToConfirm(thread.project_id, thread.id);
  // The commands come from the run that works, which everybody who reads the thread gets.
  const listed: Waiting[] = [...asked.filter((one) => one.command === null), ...pauses];
  if (toConfirm !== null) listed.push(toConfirm);
  const [task, setTask, addToTask] = useNextText();
  const [closing, setClosing] = useState(false);
  const archived = project?.archived_at != null;
  const fromChat = thread.from_chat;
  const steps = [
    { label: "Overview", address: OVERVIEW },
    { label: project?.name ?? "Project", address: projectAddress(thread.project_id) },
    { label: "Threads", address: threadsAddress(thread.project_id) },
    { label: thread.title },
  ];
  return (
    <Page>
      <PageHead
        steps={steps}
        title={thread.title}
        lead={sayOpened(thread, persons)}
        within={thread.project_id}
      >
        <ThreadChip thread={thread} runs={runs ?? []} asks={asking.size > 0} paused={pauses.length > 0} />
        {project !== null && runs !== null && (
          <ResultChip
            thread={thread}
            project={project}
            left={leftWork(runsSince(thread, runs))}
          />
        )}
        {mayAct && thread.state === "open" && (
          <Button
            aria-expanded={closing}
            onClick={() => {
              setClosing(!closing);
            }}
          >
            Close the thread
          </Button>
        )}
      </PageHead>
      <Columns>
        <Talk>
          <History label="The runs of the thread">
            <Loading unknown={noRuns}>{runs === null && "The runs are loading."}</Loading>
            {runs?.length === 0 && <None>No task was entered yet.</None>}
            <LongList soFar={soFar} shown={shown.length} of={runs?.length ?? 0} upwards>
              {shown.map((run) => [
                <Turn
                  key={run.id}
                  run={run}
                  asks={asking.has(run.id)}
                  ofThread={thread.branch}
                  offer={thread.state === "open" && !archived ? addToTask : undefined}
                  report={report}
                />,
                fromChat != null && run.place === fromChat.after_run && (
                  <ChatEnded
                    key="chat-ended"
                    project={project?.name ?? "the project"}
                    at={fromChat.moved_at}
                  />
                ),
              ])}
            </LongList>
          </History>
          <ThreadWaiting listed={listed} followed={followed} runs={runs ?? []} />
          {thread.held_by !== null && (
            <Pinned label="The line is held">
              <Held thread={thread} runs={runs ?? []} />
            </Pinned>
          )}
          {mayAct && closing && thread.state === "open" && runs !== null && (
            <Pinned label="Close the thread">
              <CloseThread
                thread={thread}
                project={project}
                entries={entries}
                runs={runs}
                held={thread.held_by !== null}
                cancel={() => {
                  setClosing(false);
                }}
              />
            </Pinned>
          )}
          <Field thread={thread} project={project}>
            <NextTask thread={thread} task={task} setTask={setTask} />
          </Field>
        </Talk>
        <Beside label="Beside the thread">
          {project !== null && project.repository === null && (
            <p className="none">The agents of this thread work on text alone.</p>
          )}
          {project !== null && project.repository !== null && (
            <Work thread={thread} runs={runs ?? []} />
          )}
          {project !== null && runs !== null && (
            <ThreadResult
              thread={thread}
              project={project}
              runs={runs}
              entries={entries}
            />
          )}
          <Loading unknown={noPoints} />
          {/* What came in above it would push a point that a link leads to out of sight. */}
          {project !== null &&
            runs !== null &&
            points !== null &&
            (entries !== null || noMemory) && (
              <>
                {point !== undefined && !points.some(({ id }) => id === point) && (
                  <NoPoint key={point} number={point} />
                )}
                <PointsOfThread
                  threadId={thread.id}
                  project={project}
                  points={points}
                  entries={entries?.points ?? null}
                  open={thread.state === "open"}
                  led={point}
                />
              </>
            )}
          {runs !== null && runs.length > 0 && (
            <section aria-label="Runs">
              <h2>Runs</h2>
              {runs.map((run) => (
                <BesideRow
                  key={run.id}
                  href={runAddress(run.id)}
                  title={`Run ${String(run.place)}`}
                  state={
                    asking.has(run.id) ? (
                      <Chip look="wait">asks</Chip>
                    ) : (
                      <RunChip state={run.state} />
                    )
                  }
                />
              ))}
            </section>
          )}
        </Beside>
      </Columns>
    </Page>
  );
}

/** The newest runs, and the one that works even when a long line stands behind it. */
function shownRuns(runs: RunOfThread[], most: number): RunOfThread[] {
  const working = runs.findIndex((run) => run.state === "running");
  const from = runs.length - most;
  return runs.slice(Math.max(0, working < 0 ? from : Math.min(from, working)));
}

/** The runs in which something waits, as far as the page knows. */
function askingRuns(
  asked: WaitingForPerson[],
  followed: ReadonlyMap<string, Agent[]>,
): Set<string> {
  const followedAsking = [...followed].filter(([, agents]) => agents.some(asksAPerson));
  return new Set([...asked.map((one) => one.run_id), ...followedAsking.map(([id]) => id)]);
}

interface FieldProps {
  thread: Thread;
  /** The project of the thread, or null while it loads. */
  project: Project | null;
  children: ReactNode;
}

/** The field for the next task, or the reason why the thread takes none. */
function Field({ thread, project, children }: FieldProps) {
  if (thread.state !== "open") return <ClosedThread thread={thread} project={project} />;
  if (project?.archived_at != null) {
    return <NoField>The project is archived. It takes no task.</NoField>;
  }
  return (
    <May act="operate" otherwise={<OnlyReading />}>
      {children}
    </May>
  );
}

/** Whether the work can be at the Git server, as far as the server knows. */
function wentOut({ result }: Thread): boolean {
  const state = result?.state;
  return (
    state === "requesting" ||
    state === "requested" ||
    state === "pushed" ||
    state === "not_requested"
  );
}

/** Where the work of the thread stands in the repository. */
function Work({ thread, runs }: { thread: Thread; runs: RunOfThread[] }) {
  // What an agent made of this work and of other work is no work of the thread.
  const last = ownRuns(runs).findLast((run) => run.branch !== null);
  const branch = thread.branch ?? last?.branch ?? null;
  const first = runs.find((run) => run.start_commit !== null);
  return (
    <section aria-label="Work of the thread">
      <h2>Work of the thread</h2>
      <Facts>
        <Fact name="Branch" wide={branch !== null}>
          {branch === null ? "none yet" : <Branch name={branch} />}
        </Fact>
        {last !== undefined && last.commit !== null && (
          <Fact name="Last commit">
            <Commit name={last.commit} />
          </Fact>
        )}
        {first !== undefined && first.start_commit !== null && (
          <Fact name="Started at">
            {first.start_branch !== null && (
              <code className="branch">{first.start_branch}</code>
            )}{" "}
            <Commit name={first.start_commit} />
          </Fact>
        )}
      </Facts>
      {last !== undefined && !wentOut(thread) && (
        <p className="hint">
          Nothing is pushed. Fetch the branch from the repository to look at the work.
        </p>
      )}
    </section>
  );
}
