import type { Directory } from "../api/directory";
import { Fact, Facts } from "../blocks/Card";
import { Link } from "../blocks/Link";
import { runAddress } from "./address";
import { showHidden } from "./hidden";
import { LinkToEntry } from "./LinkToPoint";
import "./memory.css";
import { Time } from "./Time";

type Written = NonNullable<Directory["by_subject"]>;
type Subject = Written["subjects"][number];

interface Props {
  projectId: string;
  written: Written;
  /** The entries that it names and that no agent reads any more. */
  outOfUse: number[];
}

/** The directory as an agent wrote it: the subjects, and how it came to be. */
export function DirectoryBySubject({ projectId, written, outOfUse }: Props) {
  const { subjects, model, input_tokens: tokensIn, output_tokens: tokensOut } = written;
  return (
    <>
      <p className="hint">
        The lines of all entries do not fit, so an agent sorted the entries by subject. An agent
        that reads the memory of the project gets these subjects with its task.
      </p>
      <ul className="given" aria-label="Subjects of the directory">
        {subjects.map((subject) => (
          <li key={subject.name}>
            <span className="kind">{showHidden(subject.name)}</span> {showHidden(subject.says)}
            <small className="aside">
              {" ("}
              <Where projectId={projectId} subject={subject} />)
            </small>
          </li>
        ))}
      </ul>
      {outOfUse.length > 0 && (
        <p className="hint">
          No longer in use: <Entries projectId={projectId} numbers={outOfUse} />. An agent is told
          so.
        </p>
      )}
      <Facts>
        <Fact name="Written">
          <Time value={written.written_at} /> by the model {model},{" "}
          <Link href={runAddress(written.run_id)}>see its run</Link>
        </Fact>
        <Fact name="Used">
          {tokensIn.toLocaleString()} tokens in, {tokensOut.toLocaleString()} out
        </Fact>
      </Facts>
    </>
  );
}

/** Where the entries of a subject are: their numbers, or the words that find them. */
function Where({ projectId, subject }: { projectId: string; subject: Subject }) {
  const { entries, words, found } = subject;
  if (words === null) return <Entries projectId={projectId} numbers={entries} />;
  const many = found === null ? "" : `${found.toLocaleString()} ${found === 1 ? "entry" : "entries"}, `;
  return `${many}found by “${showHidden(words)}”`;
}

function Entries({ projectId, numbers }: { projectId: string; numbers: number[] }) {
  return numbers.map((number, place) => (
    <span key={number}>
      {place > 0 && ", "}
      <LinkToEntry projectId={projectId} number={number} />
    </span>
  ));
}

/** What a run does that is to write the directory, or that it did not come to its end. */
export function StandOfWriting({ directory }: { directory: Directory }) {
  const { being_written: isWritten, failed_run_id: failed, by_subject: written } = directory;
  // While all lines fit, and with a size of 0, no agent gets what such a run writes.
  if (written === null && (directory.left_out === 0 || directory.most === 0)) return null;
  if (isWritten) {
    return (
      <p role="status">
        {written === null
          ? "The lines do not fit. An agent is sorting the entries by subject, or does so soon."
          : "An agent is writing a new directory by subject, or does so soon."}
      </p>
    );
  }
  if (failed === null) return null;
  return (
    <p role="status">
      The newest run that was to write the directory by subject failed or was stopped. The next
      change of the memory begins another one. <Link href={runAddress(failed)}>See the run</Link>
    </p>
  );
}
