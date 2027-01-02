import type { Failure, RunOfThread } from "../api/types";
import { Button } from "../blocks/Button";
import { Chip } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Said } from "../blocks/History";
import { Link } from "../blocks/Link";
import { LongText } from "../blocks/LongText";
import { takeOut } from "../live/threads";
import { useMay } from "./access";
import { runAddress } from "./address";
import { Commit } from "./Commit";
import { FileCards } from "./FileCards";
import { FilesOfText } from "./FilesOfText";
import type { ReportAgents } from "./followedRuns";
import { Formatted } from "./Formatted";
import { usePersons } from "./persons";
import type { Persons } from "./persons";
import { Progress } from "./Progress";
import { RunChip } from "./RunChip";
import { useSending } from "./sending";
import { withLines } from "./TextOfRun";
import { Time } from "./Time";
import "./turn.css";

interface Props {
  /** A run that was a text of a chat names the files that went with the text. */
  run: RunOfThread;
  /** One of its agents waits for a person. */
  asks: boolean;
  /** The branch of the thread. It stands beside the runs, not in each of them. */
  ofThread: string | null;
  /** Put a text into the field for the next task. Left out where there is no field. */
  offer: ((task: string) => void) | undefined;
  /** Where the page wants to know the agents of the run while it works. */
  report?: ReportAgents | undefined;
}

/** One run of a thread: what was asked for and what came of it. */
export function Turn({ run, asks, ofThread, offer, report }: Props) {
  const persons = usePersons();
  const { files } = run;
  return (
    <article className="turn" aria-label={`Run ${String(run.place)}`}>
      <Said
        side={isOwn(run, persons) ? "mine" : "theirs"}
        who={
          <>
            Task {run.place}
            {sayFrom(run, persons)}, <Time value={run.opened_at} />
          </>
        }
      >
        {run.purpose == null ? (
          <LongText text={run.task} whole={withLines("The whole task", run.task)} />
        ) : (
          <ToBringIn purpose={run.purpose} task={run.task} />
        )}
      </Said>
      <FilesOfText files={run.attachments} />
      <div className="card pad outcome">
        <RunHead run={run} asks={asks} />
        {run.answer !== null && (
          <div className="answer">
            <Formatted text={run.answer} />
          </div>
        )}
        {files.length > 0 && run.project_id !== null && (
          <FileCards
            label={`Files of run ${String(run.place)}`}
            projectId={run.project_id}
            files={files}
          />
        )}
        {run.failure !== null && <WhyFailed failure={run.failure} />}
        {run.branch !== null && (
          <p className="meta">
            Left its work{" "}
            {run.branch !== ofThread && (
              <>
                in <code className="branch">{run.branch}</code>{" "}
              </>
            )}
            {run.commit !== null && (
              <>
                at the commit <Commit name={run.commit} />
              </>
            )}
          </p>
        )}
        {run.messages_not_taken.map((message, index) => (
          <TooLate key={index} message={message} offer={offer} />
        ))}
        <Progress
          run={run}
          projectId={run.project_id}
          takesMessages={run.purpose !== "request_to_merge"}
          offer={offer}
          report={report}
        />
      </div>
    </article>
  );
}

/** Nobody else entered it, as far as the server knows. */
function isOwn(run: RunOfThread, { isOther }: Persons): boolean {
  return run.entered_by === "person" && !isOther(run.entered_by_user);
}

/** Who entered the task. The person who reads the page needs no word for that. */
function sayFrom(run: RunOfThread, persons: Persons): string {
  if (run.entered_by !== "person") return FROM[run.entered_by];
  return isOwn(run, persons) ? "" : ` from ${persons.inside(run.entered_by_user)}`;
}

const FROM: Record<Exclude<RunOfThread["entered_by"], "person">, string> = {
  coordinator: " from the coordinator",
  server: " from the server",
};

type Purpose = NonNullable<RunOfThread["purpose"]>;

const PURPOSES: Record<Purpose, string> = {
  joining:
    "The server lets an agent bring the result of this thread together with the start of the project.",
  check: "The server lets a second agent check how both were brought together.",
  directory: "The server lets an agent write the directory of the memory by subject.",
  request_to_merge:
    "The server lets an agent write what goes to the Git server with the result of this thread.",
};

/**
 * What a run is for that the server entered by itself. The task is
 * written for the agent, so it is folded.
 */
function ToBringIn({ purpose, task }: { purpose: Purpose; task: string }) {
  return (
    <>
      {PURPOSES[purpose]}
      <Fold summary="What the agent was told">
        <p className="quoted">{task}</p>
      </Fold>
    </>
  );
}

/** The first line of the card of a run: its state, the way to it and what can be done. */
export function RunHead({ run, asks }: { run: RunOfThread; asks: boolean }) {
  return (
    <div className="runhead">
      {asks ? <Chip look="wait">asks</Chip> : <RunChip state={run.state} />}
      <Link href={runAddress(run.id)}>Run {run.place}</Link>
      {run.state === "waiting" && <TakeOut run={run} />}
    </div>
  );
}

/** The reason of a run that failed, as the server has it. */
export function WhyFailed({ failure }: { failure: Failure }) {
  return (
    <div className="failure">
      <p>The agent failed with {failure.error}</p>
      {failure.message !== "" && <p className="quoted">{failure.message}</p>}
    </div>
  );
}

/** The button that takes a run out of its line before it begins. */
function TakeOut({ run }: { run: RunOfThread }) {
  const { sending, failed, send } = useSending();
  if (!useMay("operate")) return null;
  return (
    <>
      <Button
        small
        aria-label={`Take out run ${String(run.place)}`}
        disabled={sending}
        onClick={() => void send(() => takeOut(run.id))}
      >
        Take out
      </Button>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}

interface TooLateProps {
  message: string;
  offer: ((task: string) => void) | undefined;
}

/** A message that no agent took. It can become the next task. */
export function TooLate({ message, offer }: TooLateProps) {
  const mayAct = useMay("operate");
  return (
    <div className="note">
      <p>This message came too late for the run.</p>
      <p className="quoted">{message}</p>
      {mayAct && offer !== undefined && (
        <Button
          small
          onClick={() => {
            offer(message);
          }}
        >
          Use it as the next task
        </Button>
      )}
    </div>
  );
}
