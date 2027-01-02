import { useMemo, useState } from "react";

import type { Agent, Run } from "../api/types";
import { Loading } from "../blocks/Loading";
import { Chip } from "../blocks/Chip";
import { NoField, Pinned, Talk } from "../blocks/History";
import { Link } from "../blocks/Link";
import { Beside, Columns, Page, Sides } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import type { Step } from "../blocks/PageHead";
import { isCompacting, marksOf } from "../live/compaction";
import { useChat } from "../live/chats";
import { useTimeline } from "../live/events";
import type { Timeline as Followed } from "../live/events";
import { usePointsOfRun } from "../live/points";
import { useProject } from "../live/projects";
import { useRun } from "../live/runs";
import { useKindOf } from "../live/threads";
import { AccessTo, OnlyReading, useMay } from "./access";
import {
  OVERVIEW,
  CHATS,
  chatAddress,
  memoryAddress,
  projectAddress,
  runAddress,
  threadAddress,
  threadsAddress,
} from "./address";
import { AgentCard } from "./AgentCard";
import { AgentTree, nameAgents } from "./AgentTree";
import { asksAPerson, atWork, hasEnded, sayEnded } from "./atWork";
import { useProjectOfPage } from "./chosen";
import { Commands } from "./Commands";
import { CommandsOf } from "./CommandsOf";
import { Commit } from "./Commit";
import { Connection } from "./Connection";
import { MessageField } from "./MessageField";
import { NoPoint } from "./NoPoint";
import { NotMerged } from "./NotMerged";
import { knownOf } from "./ofPoints";
import { OnTheWay } from "./OnTheWay";
import { PointsOf } from "./PointsOf";
import { usePersons } from "./persons";
import { Question } from "./Question";
import { isAtWork } from "./result";
import { RunChip } from "./RunChip";
import "./run.css";
import { StopRun } from "./StopRun";
import { Time } from "./Time";
import { Timeline } from "./Timeline";
import { Unknown } from "./Unknown";
import { useWhoseChat } from "./whoseChat";

const WHO: Record<Exclude<Run["entered_by"], "person">, string> = {
  coordinator: "the coordinator",
  server: "the server",
};

interface Props {
  runId: string;
  /** The number of a point that a link led to. It stands open at its agent. */
  point?: number | undefined;
}

/** One run: its agents, a timeline that grows, and the agent that is picked. */
export function RunView({ runId, point }: Props) {
  const timeline = useTimeline(runId);
  const { agents, unknown } = timeline;
  const run = useRun(runId);
  const { data: points, unknown: noPoints } = usePointsOfRun(runId, timeline.events);
  const projectId = run?.project_id ?? null;
  // The acts of a run are those of its project or of its chat.
  const { data: project } = useProject(projectId);
  const { data: chat } = useChat(chatOf(run), 0);
  const whoseChat = useWhoseChat();
  const whose = chat === null ? undefined : whoseChat(chat);
  // A chat is no thread for the server, so only a run of a project asks what its thread is.
  const inConsole = useKindOf(projectId === null ? null : (run?.thread_id ?? null)) === "console";
  const isWhole = points !== null && run !== null && !isAtWork([run]);
  // A long timeline draws anew what gets another one.
  const known = useMemo(
    () => knownOf(points, agents, { inConsole, projectId, isWhole }),
    [points, agents, inConsole, projectId, isWhole],
  );
  useProjectOfPage(projectId, inConsole);
  const [chosen, setChosen] = useState<string | null>(null);
  // Something stands in the field that nobody sent yet.
  const [writes, setWrites] = useState(false);
  const root = agents.find((agent) => agent.parent_id === null);
  const withPoint = point === undefined ? undefined : known.points.get(point)?.agent?.id;
  // Until a person picks one it is the agent that works.
  const picked =
    agents.find((agent) => agent.id === (withPoint ?? chosen)) ?? atWork(agents)[0] ?? root;

  function pick(id: string) {
    setChosen(id);
    // The address names a point of another agent. It would lead nowhere a second time.
    if (point !== undefined && id !== withPoint) window.location.replace(runAddress(runId));
  }

  /** Whoever begins something for an agent has picked it. So no other one gets it. */
  function stay() {
    if (picked !== undefined) setChosen(picked.id);
  }

  if (unknown) return <Unknown what="run" />;
  return (
    <AccessTo at={project ?? chat}>
      <Page>
        <PageHead
          steps={run === null ? undefined : stepsTo(run, inConsole)}
          title={nameOf(run)}
          lead={run === null ? undefined : <Began run={run} whose={whose} />}
          tabName={run === null ? nameOf(run) : `${nameOf(run)} of ${run.thread}`}
          within={projectId}
        >
          {agents.some(asksAPerson) ? (
            <Chip look="wait">asks</Chip>
          ) : (
            run !== null && <RunChip state={run.state} />
          )}
          {root !== undefined && !hasEnded(root) && <StopRun runId={runId} />}
        </PageHead>
        <Columns three>
          <Talk>
            <Timeline
              timeline={timeline}
              run={run}
              known={known}
              picked={picked}
              pick={pick}
            />
            <Waiting timeline={timeline} picked={picked} projectId={projectId} />
            <Field
              picked={picked}
              agents={agents}
              projectId={projectId}
              chat={chatOf(run)}
              leaves={leaves(run)}
              writes={writes}
              hold={(holds) => {
                setWrites(holds);
                if (holds) stay();
              }}
            />
          </Talk>
          {picked !== undefined && (
            <Sides>
              <Beside label="The agents of the run" left>
                <section aria-label="Agents">
                  <h2>Agents</h2>
                  <AgentTree agents={agents} picked={picked.id} pick={pick} />
                </section>
                <NotMerged
                  events={timeline.events}
                  agents={agents}
                  names={known.names}
                  pick={pick}
                />
              </Beside>
              <Beside label="The agent that is picked">
                <AgentCard
                  agent={picked}
                  name={known.names.get(picked.id) ?? ""}
                  marks={marksOf(timeline.events, picked.id)}
                  compacts={isCompacting(timeline.events, picked.id)}
                  takesWords={!leaves(run)}
                  stay={stay}
                />
                {point !== undefined && isWhole && !known.points.has(point) && (
                  <NoPoint key={point} number={point} />
                )}
                <Loading unknown={noPoints} />
                <PointsOf agent={picked} agents={agents} known={known} led={point} />
                <CommandsOf
                  events={timeline.events.filter((event) => event.agent_id === picked.id)}
                />
              </Beside>
            </Sides>
          )}
        </Columns>
      </Page>
    </AccessTo>
  );
}

/** Who entered the run and when, and what the remote had when it began. */
function Began({ run, whose }: { run: Run; whose: string | undefined }) {
  const { first, inside } = usePersons();
  // A run of a project without a remote has none of the two.
  const { remote_branch: branch, remote_commit: commit } = run;
  return (
    <>
      {whose !== undefined && `${whose}. `}
      {run.state === "waiting" ? "It waits in line. " : ""}
      Entered by{" "}
      {run.entered_by === "person" ? inside(run.entered_by_user) : WHO[run.entered_by]},{" "}
      <Time value={run.opened_at} />.
      {run.stopped_by_user != null && ` ${first(run.stopped_by_user)} stopped it.`}
      {branch && commit && (
        <>
          {" "}
          <span>
            The remote had <code className="branch">{branch}</code> at{" "}
            <Commit name={commit} /> when the run began
          </span>
          .
        </>
      )}
    </>
  );
}

interface WaitingProps {
  timeline: Followed;
  picked: Agent | undefined;
  /** The project of the run, or null in a chat. */
  projectId: string | null;
}

/** What waits for a person in this run. It stands above the field. */
function Waiting({ timeline, picked, projectId }: WaitingProps) {
  const { agents, events, connected } = timeline;
  const names = nameAgents(agents);
  const root = agents.find((agent) => agent.parent_id === null);
  const onTheWay = picked?.messages ?? [];
  const mayAct = useMay("operate");
  const mayDecide = useMay("own");
  // A command is shown to everybody who reads the run. The rest is for those who may act.
  const commands = agents.some((agent) => agent.commands.length > 0);
  const toAct = mayAct && (agents.some(asksAPerson) || onTheWay.length > 0);
  const own = mayAct && (root?.question != null || onTheWay.length > 0);
  return (
    <>
      <Connection connected={connected} known={events.length > 0} />
      {(commands || toAct) && (
        <Pinned label={own || (commands && mayDecide) ? "Waiting for you" : "Waiting"}>
          {mayAct && root !== undefined && root.question !== null && (
            // The key empties the field for the next question.
            <Question
              key={root.question}
              agentId={root.id}
              question={root.question}
              projectId={projectId}
            />
          )}
          {agents.map((agent) => (
            <Commands key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} />
          ))}
          {mayAct && <OnTheWay messages={onTheWay} />}
        </Pinned>
      )}
    </>
  );
}

interface FieldProps {
  picked: Agent | undefined;
  agents: Agent[];
  /** The project of the run, or null in a chat. */
  projectId: string | null;
  /** The id of the chat that the run belongs to, or null. */
  chat: string | null;
  /** What its agent writes leaves the system. */
  leaves: boolean;
  /** Something stands in the field. It stays there when the agent ends. */
  writes: boolean;
  hold: (holds: boolean) => void;
}

/** The field to write to the agent that is picked, or the reason why there is none. */
function Field({ picked, agents, projectId, chat, leaves, writes, hold }: FieldProps) {
  const mayWrite = useMay("operate");
  if (picked === undefined) return null;
  if (!mayWrite) return <OnlyReading />;
  const name = nameAgents(agents).get(picked.id) ?? "";
  if (hasEnded(picked) && !writes) return <NoField>{sayEnded(name)}</NoField>;
  if (chat !== null) {
    // The server refuses a text beside the line of a chat. Its later runs would not know it.
    return (
      <NoField>
        The agent of a chat takes no message here. Write the next text{" "}
        <Link href={chatAddress(chat)}>into the chat</Link>.
      </NoField>
    );
  }
  if (leaves) {
    return (
      <NoField>
        Nobody can write to this agent. What it writes goes to the Git server of the project.
      </NoField>
    );
  }
  return (
    <MessageField
      agent={picked}
      name={name}
      projectId={projectId}
      alone
      others={!agents.every(hasEnded)}
      hold={hold}
    />
  );
}

/** The agent of a request to merge writes a text that others read outside. */
function leaves(run: Run | null): boolean {
  return run?.purpose === "request_to_merge";
}

/** A thread without a project is a chat. */
function chatOf(run: Run | null): string | null {
  return run === null || run.project_id !== null ? null : run.thread_id;
}

function nameOf(run: Run | null): string {
  return run === null ? "Run" : `Run ${String(run.place)}`;
}

/** The way to a run, through its project and its thread, or through its chat. */
function stepsTo(run: Run, inConsole: boolean): Step[] {
  const overview = { label: "Overview", address: OVERVIEW };
  if (run.project_id === null) {
    // A thread without a project is a chat.
    return [
      overview,
      { label: "Chats", address: CHATS },
      { label: run.thread, address: chatAddress(run.thread_id) },
      { label: nameOf(run) },
    ];
  }
  const ofProject = projectAddress(run.project_id);
  // The console is in no list of threads. It is the first page of its project.
  const above = inConsole
    ? [{ label: "Console", address: ofProject }]
    : run.purpose === "directory"
      ? // Its thread is in no list either, and the memory shows what came of it.
        [{ label: "Memory", address: memoryAddress(run.project_id) }]
    : [
        { label: "Threads", address: threadsAddress(run.project_id) },
        { label: run.thread, address: threadAddress(run.thread_id) },
      ];
  return [
    overview,
    { label: run.project ?? "", address: ofProject },
    ...above,
    { label: nameOf(run) },
  ];
}
