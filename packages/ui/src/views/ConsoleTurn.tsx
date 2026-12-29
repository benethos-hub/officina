import type { Notice, RunOfThread, Thread } from "../api/types";
import { Acts } from "./Acts";
import { runAddress, threadAddress } from "./address";
import { Chip } from "../blocks/Chip";
import { RunChip } from "./RunChip";
import type { Look } from "../blocks/Chip";
import { Formatted } from "./Formatted";
import { Progress } from "./Progress";
import { Time } from "./Time";
import { TakeOut, TooLate, WhyFailed } from "./Turn";

interface Props {
  run: RunOfThread;
  /** The threads in which the work is done. */
  threads: Thread[];
  /** The coordinator waits for a person in this run. */
  asks: boolean;
  /** Put a text into the field for the coordinator. */
  offer: (text: string) => void;
}

/** One run of the console: what was said to the coordinator and what it did. */
export function ConsoleTurn({ run, threads, asks, offer }: Props) {
  const name = `Run ${String(run.place)}`;
  if (run.folds_to != null)
    return <Fold run={run} name={name} to={run.folds_to} />;
  return (
    <article className="turn" aria-label={name}>
      {run.notices.length === 0 ? (
        <div className={run.entered_by === "person" ? "task me" : "task"}>
          <small>
            {run.entered_by === "person" ? "You" : "The server"},{" "}
            <Time value={run.opened_at} />
          </small>
          {run.task}
        </div>
      ) : (
        <Notices notices={run.notices} />
      )}
      <div className="card pad said">
        <div className="marks">
          {asks ? <Chip look="wait">asks</Chip> : <RunChip state={run.state} />}
          <a className="title" href={runAddress(run.id)}>
            {name}
          </a>
          {run.state === "waiting" && <TakeOut runId={run.id} />}
        </div>
        {run.answer !== null && (
          <div className="answer">
            <Formatted text={run.answer} />
          </div>
        )}
        {run.summary != null && (
          <details>
            <summary>What later runs know of this one</summary>
            <p className="quoted">{run.summary}</p>
          </details>
        )}
        <Acts run={run} threads={threads} />
        {run.failure !== null && <WhyFailed failure={run.failure} />}
        {run.messages_not_taken.map((message, index) => (
          <TooLate key={index} message={message} offer={offer} />
        ))}
        {run.state === "running" && <Progress runId={run.id} />}
      </div>
    </article>
  );
}

interface FoldProps {
  run: RunOfThread;
  name: string;
  /** The last run that is folded. */
  to: number;
}

/** A run that folds the summaries of older ones into the summary of the conversation. */
function Fold({ run, name, to }: FoldProps) {
  const runs = `the runs up to ${String(to)}`;
  const written = run.state === "finished" ? run.conversation : null;
  const atWork = run.state === "opened" || run.state === "running";
  return (
    <article className="turn" aria-label={name}>
      <div className="card pad">
        <div className="marks">
          <RunChip state={run.state} />
          <a className="title" href={runAddress(run.id)}>
            {name}
          </a>
          <span className="meta">
            {atWork && `The coordinator sums up ${runs}.`}
            {!atWork && written != null && `The coordinator summed up ${runs}.`}
            {!atWork &&
              written == null &&
              `It did not sum up ${runs}. It tries again.`}
          </span>
        </div>
        {run.state === "running" && <Progress runId={run.id} takesMessages={false} />}
        {written != null && (
          <details>
            <summary>The conversation so far</summary>
            <p className="quoted">{written}</p>
          </details>
        )}
        {run.failure !== null && <WhyFailed failure={run.failure} />}
      </div>
    </article>
  );
}

const REASONS: Record<Notice["reason"], [Look, string]> = {
  finished: ["ok", "finished"],
  failed: ["bad", "failed"],
  stopped: ["idle", "stopped"],
  asks: ["wait", "asks"],
};

/** What the server told the coordinator about threads. */
function Notices({ notices }: { notices: Notice[] }) {
  return (
    <ul className="card pad told" aria-label="From the server">
      {notices.map((notice, index) => {
        const [look, word] = REASONS[notice.reason];
        return (
          <li key={index}>
            <span className="marks">
              <Chip look={look}>{word}</Chip>
              <a className="title" href={threadAddress(notice.thread_id)}>
                {notice.thread}
              </a>
              <span className="meta">
                <a href={runAddress(notice.run_id)}>its run</a>
                <Time value={notice.time} />
              </span>
            </span>
            {notice.text !== "" && (
              <details>
                <summary>
                  {notice.reason === "asks" ? "Question" : "Result"}
                </summary>
                <p className="quoted">{notice.text}</p>
              </details>
            )}
          </li>
        );
      })}
    </ul>
  );
}
