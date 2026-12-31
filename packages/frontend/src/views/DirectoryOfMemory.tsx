import type { Directory } from "../api/directory";
import type { Project } from "../api/types";
import { Fold } from "../blocks/Fold";
import { useDirectory } from "../live/memory";
import { OnePoint } from "./FoundPoints";
import { LinkToEntry } from "./LinkToPoint";
import "./memory.css";

/**
 * What an agent gets as the directory of the memory right now. It is folded, since a person
 * reads the entries themselves. A server without a directory gets no such part.
 */
export function DirectoryOfMemory({ project }: { project: Project }) {
  if (project.directory_size === undefined) return null;
  return (
    <section className="limits" aria-label="The directory">
      <Fold summary="What an agent gets as the directory" onDemand>
        <Lines projectId={project.id} />
      </Fold>
    </section>
  );
}

function Lines({ projectId }: { projectId: string }) {
  const { data: directory, unknown } = useDirectory(projectId);
  if (directory === null) {
    return (
      <p className="hint">
        {unknown
          ? "The server is older than this page and does not show it."
          : "The directory is loading."}
      </p>
    );
  }
  const { lines } = directory;
  return (
    <>
      <p className="hint">{sayWhat(directory)}</p>
      {lines.length > 0 && (
        <ul className="given" aria-label="Lines of the directory">
          {lines.map(({ id, kind, outcome, line }) => (
            <OnePoint
              key={id}
              kind={kind}
              text={line}
              about={
                <>
                  {outcome !== null && `${outcome}, `}
                  <LinkToEntry projectId={projectId} number={id} />
                </>
              }
            />
          ))}
        </ul>
      )}
      {sayRest(directory).map((sentence) => (
        <p key={sentence} className="hint">
          {sentence}
        </p>
      ))}
    </>
  );
}

function sayWhat({ lines, size, most, left_out: left }: Directory): string {
  if (lines.length > 0) {
    return `An agent that reads the memory of the project gets these lines with its task, the newest first. They take ${size.toLocaleString()} of ${most.toLocaleString()} characters.`;
  }
  return left > 0
    ? `No line fits into ${most.toLocaleString()} characters, so an agent gets no directory.`
    : "There is no entry for the directory.";
}

/** What an agent gets in another way. */
function sayRest({ left_out: left, whole }: Directory): string[] {
  const rest = [];
  if (left > 0) {
    const more = left === 1 ? "1 entry does not fit" : `${left.toLocaleString()} entries do not fit`;
    rest.push(`${more}. An agent is told how many there are and finds them by their words.`);
  }
  if (whole > 0) {
    rest.push(
      whole === 1
        ? "1 pinned entry goes along whole, so it has no line here."
        : `${whole.toLocaleString()} pinned entries go along whole, so they have no line here.`,
    );
  }
  return rest;
}
