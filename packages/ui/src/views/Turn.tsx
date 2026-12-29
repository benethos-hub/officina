import type { Failure, RunOfThread } from "../api/types";
import { takeOut } from "../live/threads";
import { runAddress } from "./address";
import { Chip } from "../blocks/Chip";
import { RunChip } from "./RunChip";
import { Commit } from "./Commit";
import { Formatted } from "./Formatted";
import { Progress } from "./Progress";
import { useSending } from "./sending";
import { Time } from "./Time";

interface Props {
  run: RunOfThread;
  /** One of its agents waits for a person. */
  asks: boolean;
  /** Put a text into the field for the next task. */
  offer: (task: string) => void;
}

/** One run of a thread: what was asked for and what came of it. */
export function Turn({ run, asks, offer }: Props) {
  return (
    <article className="turn" aria-label={`Run ${String(run.place)}`}>
      <div className="task">
        <small>
          Task {run.place}
          {run.entered_by === "coordinator" && " from the coordinator"},{" "}
          <Time value={run.opened_at} />
        </small>
        {run.task}
      </div>
      <div className="card pad">
        <div className="marks">
          {asks ? <Chip look="wait">asks</Chip> : <RunChip state={run.state} />}
          <a className="title" href={runAddress(run.id)}>
            Run {run.place}
          </a>
          {run.state === "waiting" && <TakeOut runId={run.id} />}
        </div>
        {run.answer !== null && (
          <div className="answer">
            <Formatted text={run.answer} />
          </div>
        )}
        {run.failure !== null && <WhyFailed failure={run.failure} />}
        {run.branch !== null && (
          <p className="meta">
            <span>
              Left its work in <code className="branch">{run.branch}</code>{" "}
              {run.commit !== null && <Commit name={run.commit} />}
            </span>
          </p>
        )}
        {run.messages_not_taken.map((message, index) => (
          <TooLate key={index} message={message} offer={offer} />
        ))}
        {run.state === "running" && <Progress runId={run.id} />}
      </div>
    </article>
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

export function TakeOut({ runId }: { runId: string }) {
  const { sending, failed, send } = useSending();
  return (
    <>
      <button
        type="button"
        disabled={sending}
        onClick={() => void send(() => takeOut(runId))}
      >
        Take out
      </button>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}

interface TooLateProps {
  message: string;
  offer: (task: string) => void;
}

/** A message that no agent took. It can become the next task. */
export function TooLate({ message, offer }: TooLateProps) {
  return (
    <div className="note">
      <p>This message came too late for the run.</p>
      <p className="quoted">{message}</p>
      <button
        type="button"
        onClick={() => {
          offer(message);
        }}
      >
        Use it as the next task
      </button>
    </div>
  );
}
