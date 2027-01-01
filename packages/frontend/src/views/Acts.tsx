import type { Event, Project, RunOfThread, Thread } from "../api/types";
import { actsIn, useStoredEvents } from "../live/acts";
import type { Act } from "../live/acts";
import { useTimeline } from "../live/events";
import { usePoint } from "../live/points";
import {
  attachmentsAddress,
  entryAddress,
  instructionsAddress,
  threadAddress,
} from "./address";
import type { Attached } from "./address";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { showHidden } from "./hidden";
import { usePersons } from "./persons";
import { PointsGone } from "./PointsGone";
import { shortOf } from "./short";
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
  return <OfRunAtEnd runId={run.id} state={run.state} {...rest} />;
}

interface OfRunProps extends Omit<Props, "run"> {
  runId: string;
  /** What it marked itself was only offered. */
  offers?: boolean;
}

function OfRunAtWork(props: OfRunProps) {
  return <Both events={useTimeline(props.runId).events} {...props} />;
}

function OfRunAtEnd({ state, ...rest }: OfRunProps & { state: RunOfThread["state"] }) {
  const events = useStoredEvents(rest.runId);
  if (state === "stopped" && events?.length === 0) {
    return <p className="meta">It ended before it began, so the coordinator did not read this.</p>;
  }
  return <Both events={events ?? []} offers={state !== "finished"} {...rest} />;
}

/** What it did with threads and notes, and below that what it did with points. */
function Both({ threads, ...rest }: OfRunProps & { events: Event[] }) {
  return (
    <>
      <List events={rest.events} threads={threads} project={rest.project} />
      <PointsGone {...rest} />
    </>
  );
}

const WORDS: Record<Act["did"], [Look, string]> = {
  open_thread: ["run", "opened"],
  add_task: ["run", "task"],
  message_thread: ["idle", "message"],
  answer_thread: ["ok", "answered"],
  release_thread: ["run", "let go on"],
  close_thread: ["idle", "closed"],
  checked_result: ["wait", "checked"],
  // A note had a name once. A new one that was refused has the same word.
  write_note: ["idle", "note"],
  remove_note: ["idle", "note removed"],
  wrote_note: ["idle", "wrote a note"],
  changed_note: ["idle", "changed a note"],
  took_note_back: ["idle", "took a note back"],
  add_link: ["idle", "link added"],
  changed_link: ["idle", "link changed"],
  remove_link: ["idle", "link removed"],
  remove_result: ["idle", "result removed"],
  save_attachment: ["idle", "attachment saved"],
  remove_attachment: ["idle", "attachment removed"],
  add_folder: ["idle", "folder added"],
  remove_folder: ["idle", "folder removed"],
  change_instructions: ["idle", "instructions changed"],
  save_text: ["idle", "file saved"],
  change_project_file: ["idle", "file changed"],
  ask_above: ["wait", "asked you"],
};

function List({ events, threads, project }: Omit<Props, "run"> & { events: Event[] }) {
  const acts = actsIn(events);
  if (acts.length === 0) return null;
  return (
    <ul className="acts" aria-label="What the coordinator did">
      {acts.map((act) => (
        <One key={act.position} act={act} thread={find(act, threads)} project={project} />
      ))}
    </ul>
  );
}

interface OneProps {
  act: Act;
  thread: Thread | undefined;
  project: Project;
}

function One({ act, thread, project }: OneProps) {
  const { first } = usePersons();
  const [look, word] = WORDS[act.did];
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
        ) : act.note !== null ? (
          <ToNote projectId={project.id} number={act.note} text={act.text} />
        ) : act.did === "change_instructions" && act.refused === null ? (
          <Link href={instructionsAddress(project.id)}>Instructions of the project</Link>
        ) : act.name !== null && partWith(act) !== null ? (
          <Link href={attachmentsAddress(project.id, partWith(act) ?? "files")}>
            {showHidden(act.name)}
          </Link>
        ) : (
          showHidden(act.name ?? nameIn(act) ?? "")
        )}
        {/* An agent named it. It is a text and no link, as in the settings. */}
        {act.address !== null && <span className="address">{showHidden(act.address)}</span>}
      </span>
      {act.before !== null && (
        <p className="because">
          {act.lostInside && "It may not lead inside the network of the workers any more. "}
          Its address before was {showHidden(act.before)}
        </p>
      )}
      {act.gone !== null && <p className="because">{showHidden(act.gone)}</p>}
      {act.reason !== "" && <p className="because">{showHidden(act.reason)}</p>}
      {act.refused !== null && <p className="hint">{act.refused}</p>}
      {act.went !== null && (
        <Fold summary={act.text === null ? "What it took out" : "What stood there"}>
          <p className="quoted">{showHidden(act.went)}</p>
        </Fold>
      )}
      {act.text !== null && (
        <Fold summary={wrote(act)}>
          <p className="quoted">{act.text}</p>
        </Fold>
      )}
      {act.earlier === "" && <p className="because">The project had no instructions before.</p>}
      {act.earlier !== null && act.earlier !== "" && (
        <Fold summary="All the instructions as they were before">
          <p className="quoted">{showHidden(act.earlier)}</p>
        </Fold>
      )}
      {act.answer !== null && act.answeredBy != null && (
        <p className="hint">{first(act.answeredBy)} answered:</p>
      )}
      {act.answer !== null && <p className="quoted">{act.answer}</p>}
    </li>
  );
}

/** What stands above the text of an act. */
function wrote({ did, went }: Act): string {
  if (did !== "change_instructions") return "What it wrote";
  return went === null ? "What it added at the end" : "What stands there now";
}

/** The part of the attachments that holds what an act put there. */
const PUT_INTO: Partial<Record<Act["did"], Attached>> = {
  add_link: "links",
  changed_link: "links",
  save_attachment: "files",
  add_folder: "folders",
};

/** It put this among the attachments of the project, so the way there says something. */
function partWith({ did, refused }: Act): Attached | null {
  return refused === null ? (PUT_INTO[did] ?? null) : null;
}

interface NoteProps {
  projectId: string;
  number: number;
  /** What the coordinator wrote. Null when it took the note back. */
  text: string | null;
}

/** The way to a note, by its first line. */
function ToNote({ projectId, number, text }: NoteProps) {
  if (text === null) return <ToNoteByNumber projectId={projectId} number={number} />;
  return (
    <Link href={entryAddress(projectId, number)}>{showHidden(shortOf(text))}</Link>
  );
}

function ToNoteByNumber({ projectId, number }: Omit<NoteProps, "text">) {
  const { data: note } = usePoint(number);
  const text = note?.text ?? `Note ${String(number)}`;
  return <ToNote projectId={projectId} number={number} text={text} />;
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
