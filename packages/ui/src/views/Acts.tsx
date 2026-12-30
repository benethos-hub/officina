import type { Event, Project, RunOfThread, Thread } from "../api/types";
import { actsIn, useStoredEvents } from "../live/acts";
import type { Act } from "../live/acts";
import { useTimeline } from "../live/events";
import { threadAddress } from "./address";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { PointsGone } from "./PointsGone";
import "./turn.css";

interface Props {
  run: RunOfThread;
  project: Project;
  /** The threads in which the work is done, the newest first. */
  threads: Thread[];
}

/** What the coordinator did in a run of the console, while it works and after it. */
export function Acts({ run, ...rest }: Props) {
  if (run.state === "waiting") return null;
  if (run.state === "opened" || run.state === "running") {
    return <OfRunAtWork runId={run.id} {...rest} />;
  }
  return <OfRunAtEnd runId={run.id} offers={run.state !== "finished"} {...rest} />;
}

interface OfRunProps extends Omit<Props, "run"> {
  runId: string;
  /** What it marked itself was only offered. */
  offers?: boolean;
}

function OfRunAtWork(props: OfRunProps) {
  return <Both events={useTimeline(props.runId).events} {...props} />;
}

function OfRunAtEnd(props: OfRunProps) {
  return <Both events={useStoredEvents(props.runId) ?? []} {...props} />;
}

/** What it did with threads and notes, and below that what it did with points. */
function Both({ threads, ...rest }: OfRunProps & { events: Event[] }) {
  return (
    <>
      <List events={rest.events} threads={threads} />
      <PointsGone {...rest} />
    </>
  );
}

const WORDS: Record<Act["tool"], [Look, string]> = {
  open_thread: ["run", "opened"],
  add_task: ["run", "task"],
  message_thread: ["idle", "message"],
  answer_thread: ["ok", "answered"],
  release_thread: ["run", "let go on"],
  close_thread: ["idle", "closed"],
  write_note: ["idle", "note"],
  remove_note: ["idle", "note removed"],
  ask_above: ["wait", "asked you"],
};

function List({ events, threads }: { events: Event[]; threads: Thread[] }) {
  const acts = actsIn(events);
  if (acts.length === 0) return null;
  return (
    <ul className="acts" aria-label="What the coordinator did">
      {acts.map((act) => (
        <One key={act.position} act={act} thread={find(act, threads)} />
      ))}
    </ul>
  );
}

function One({ act, thread }: { act: Act; thread: Thread | undefined }) {
  const [look, word] = WORDS[act.tool];
  return (
    <li>
      <span className="marks">
        {act.refused === null ? (
          <Chip look={look}>{word}</Chip>
        ) : (
          <Chip look="bad">{`not done: ${word}`}</Chip>
        )}
        {thread !== undefined ? (
          <Link href={threadAddress(thread.id)}>{thread.title}</Link>
        ) : (
          (act.note ?? nameIn(act))
        )}
      </span>
      {act.refused !== null && <p className="hint">{act.refused}</p>}
      {act.text !== null && (
        <Fold summary="What it wrote">
          <p className="quoted">{act.text}</p>
        </Fold>
      )}
      {act.answer !== null && <p className="quoted">{act.answer}</p>}
    </li>
  );
}

function find({ thread }: Act, threads: Thread[]): Thread | undefined {
  if (thread === null) return undefined;
  if ("short" in thread) return threads.find((one) => one.short === thread.short);
  return threads.find(
    (one) => one.opened_by === "coordinator" && one.title === thread.title,
  );
}

function nameIn({ thread }: Act): string | null {
  if (thread === null) return null;
  return "short" in thread ? thread.short : thread.title;
}
