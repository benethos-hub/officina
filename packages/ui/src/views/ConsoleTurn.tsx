import type { Notice, RunOfThread, Thread } from "../api/types";
import { Acts } from "./Acts";
import { runAddress, threadAddress } from "./address";
import { Chip, RunChip } from "./Chip";
import type { Look } from "./Chip";
import { MessageToRun } from "./MessageToRun";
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
        {run.answer !== null && <p className="answer asked">{run.answer}</p>}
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
        {run.state === "running" && <MessageToRun runId={run.id} />}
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
                <summary>{notice.reason === "asks" ? "Question" : "Result"}</summary>
                <p className="quoted">{notice.text}</p>
              </details>
            )}
          </li>
        );
      })}
    </ul>
  );
}
