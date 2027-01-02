import type { Notice, Project, RunOfThread, Thread } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Said } from "../blocks/History";
import { HistoryMark } from "../blocks/HistoryMark";
import { Link } from "../blocks/Link";
import { LongText } from "../blocks/LongText";
import { useStoredEvents } from "../live/acts";
import { Acts } from "./Acts";
import { runAddress, threadAddress } from "./address";
import { FileCards } from "./FileCards";
import { FilesOfText } from "./FilesOfText";
import { Formatted } from "./Formatted";
import { showHidden } from "./hidden";
import { usePersons } from "./persons";
import { PointsGone } from "./PointsGone";
import type { ReportAgents } from "./followedRuns";
import { Progress } from "./Progress";
import { RunChip } from "./RunChip";
import { withLines } from "./TextOfRun";
import { Time } from "./Time";
import { RunHead, TooLate, WhyFailed } from "./Turn";
import "./turn.css";

interface Props {
  run: RunOfThread;
  project: Project;
  /** The threads in which the work is done. */
  threads: Thread[];
  /** The coordinator waits for a person in this run. */
  asks: boolean;
  /** Put a text into the field for the coordinator. Left out where there is no field. */
  offer: ((text: string) => void) | undefined;
  /** Where the page wants to know the agents of the run. */
  report: ReportAgents;
}

/** One run of the console: what was said to the coordinator and what it did. */
export function ConsoleTurn({ run, project, threads, asks, offer, report }: Props) {
  const { first, isOther } = usePersons();
  const name = `Run ${String(run.place)}`;
  if (run.folds_to != null) {
    const folding = { run, name, to: run.folds_to, project, report };
    return <Folding {...folding} />;
  }
  const writer = run.entered_by_user;
  const byOther = isOther(writer);
  const mine = run.entered_by === "person" && !byOther;
  // The turn is about what woke the coordinator. The rest went along with it.
  const woken = run.notices.filter((notice) => notice.wakes);
  const along = run.notices.filter((notice) => !notice.wakes);
  // What the coordinator saved itself, and what the threads saved that it was woken for.
  // An attachment that the coordinator saved stands among its acts. It gets no card too.
  const files = [run, ...woken]
    .flatMap((one) => one.files)
    .filter((file) => file.belongs_to !== "attachments");
  return (
    <article className="turn" aria-label={name}>
      {woken.length === 0 ? (
        <Said
          side={mine ? "mine" : "theirs"}
          who={
            <>
              {mine ? "You" : byOther ? first(writer) : "The server"}, <Time value={run.opened_at} />
            </>
          }
        >
          <LongText text={run.task} whole={withLines("The whole message", run.task)} />
        </Said>
      ) : (
        <Notices label="From the server" notices={woken} />
      )}
      <FilesOfText files={run.attachments} />
      <ToldAlong notices={along} />
      <div className="card pad outcome">
        <RunHead run={run} asks={asks} />
        {run.answer !== null && (
          <div className="answer">
            <Formatted text={run.answer} />
          </div>
        )}
        {files.length > 0 && (
          <FileCards
            label={`Files of run ${String(run.place)}`}
            projectId={project.id}
            files={files}
            withThread
          />
        )}
        {run.summary != null && (
          <Fold summary="What later runs know of this one">
            <p className="quoted">{run.summary}</p>
          </Fold>
        )}
        <Acts run={run} project={project} threads={threads} />
        {run.failure !== null && <WhyFailed failure={run.failure} />}
        {run.messages_not_taken.map((message, index) => (
          <TooLate key={index} message={message} offer={offer} />
        ))}
        <Progress run={run} projectId={project.id} offer={offer} report={report} />
      </div>
    </article>
  );
}

interface FoldingProps {
  run: RunOfThread;
  name: string;
  /** The last run that is folded. */
  to: number;
  project: Project;
  report: ReportAgents;
}

/**
 * A run that folds the summaries of older ones into the summary of the conversation. Once
 * that is written it is a mark across the talk, as a compaction is in the history of an
 * agent. For a person both are the same thing.
 */
function Folding({ run, name, to, project, report }: FoldingProps) {
  const { inside } = usePersons();
  // The server folds by itself too. Two marks can follow one press of a person.
  const asked = run.entered_by === "person";
  const began = asked ? `, as ${inside(run.entered_by_user)} asked` : " by itself";
  const runs = `the runs up to ${String(to)}`;
  const written = run.state === "finished" ? run.conversation : null;
  const atWork = run.state === "opened" || run.state === "running";
  if (written != null) {
    return (
      <article className="turn" aria-label={name}>
        <HistoryMark
          title={`The coordinator summed up ${runs}${began}`}
          about={<Time value={run.opened_at} />}
        >
          <AskedFor run={run} />
          <p className="hint">
            What stands above is still here. The coordinator knows it from this summary.
          </p>
          <Formatted text={written} />
          <Offered runId={run.id} project={project} />
          <p className="meta">
            <Link href={runAddress(run.id)}>{name}</Link> wrote it.
          </p>
        </HistoryMark>
      </article>
    );
  }
  return (
    <article className="turn" aria-label={name}>
      <div className="card pad outcome">
        <div className="runhead">
          <RunChip state={run.state} />
          <Link href={runAddress(run.id)}>{name}</Link>
          <small>
            {atWork
              ? // Who asked for it stands below.
                `The coordinator sums up ${runs}${asked ? "" : began}.`
              : `It did not sum up ${runs}. It tries again.`}
          </small>
        </div>
        <AskedFor run={run} />
        <Progress
          run={run}
          projectId={project.id}
          takesMessages={false}
          report={report}
        />
        {!atWork && <Offered runId={run.id} project={project} />}
        {run.failure !== null && <WhyFailed failure={run.failure} />}
      </div>
    </article>
  );
}

/** Who asked for a fold, when it did not come by itself, and what it is to keep. */
function AskedFor({ run }: { run: RunOfThread }) {
  const { first } = usePersons();
  if (run.entered_by !== "person") return null;
  const keep = run.keep;
  return (
    <div>
      <p className="hint">
        {first(run.entered_by_user)} asked for it{keep !== null && " and said what to keep"},{" "}
        <Time value={run.opened_at} />.
      </p>
      {keep !== null && <p className="quoted">{showHidden(keep)}</p>}
    </div>
  );
}

/** What such a run marked for the memory, so that it is not lost with the summaries. */
function Offered({ runId, project }: { runId: string; project: Project }) {
  const events = useStoredEvents(runId) ?? [];
  return <PointsGone events={events} runId={runId} project={project} offers />;
}

/** The state of a thread in a notice, and what its text is. */
const REASONS: Record<Notice["reason"], [Look, string, string]> = {
  finished: ["ok", "finished", "Result"],
  failed: ["bad", "failed", "Result"],
  stopped: ["idle", "stopped", "Result"],
  asks: ["wait", "asks", "Question"],
  stayed_out: ["wait", "not brought in", "Why"],
  // One word for every reason of the result. A request can be there, or nobody knows.
  not_requested: ["wait", "request", "Why"],
  closed: ["idle", "closed", "Result"],
};

/**
 * What happened since the run before in threads that persons run without the coordinator.
 * No run begins for it, so it goes along with the next one.
 */
function ToldAlong({ notices }: { notices: Notice[] }) {
  const newest = notices.at(-1);
  if (newest === undefined) return null;
  const more = notices.length - 1;
  const rest = more === 0 ? "" : ` and ${String(more)} more thread${more === 1 ? "" : "s"}`;
  return (
    <Fold summary={`Told with it: ${newest.thread}${rest}`}>
      <Notices label="Told with it" notices={notices} />
    </Fold>
  );
}

/** What the server told the coordinator about threads. */
function Notices({ label, notices }: { label: string; notices: Notice[] }) {
  return (
    <ul className="card told" aria-label={label}>
      {notices.map((notice, index) => {
        const [look, word, what] = REASONS[notice.reason];
        return (
          <li key={index}>
            <span className="marks">
              <Chip look={look}>{word}</Chip>
              <Link href={threadAddress(notice.thread_id)}>{notice.thread}</Link>
              <small>
                <Link href={runAddress(notice.run_id)}>its run</Link>,{" "}
                <Time value={notice.time} />
              </small>
            </span>
            {notice.text !== "" && (
              <Fold summary={what}>
                <p className="quoted">{notice.text}</p>
              </Fold>
            )}
          </li>
        );
      })}
    </ul>
  );
}
