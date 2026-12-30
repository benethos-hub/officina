import type { Project, ResultOfThread, Thread } from "../api/types";
import { Button } from "../blocks/Button";
import { Fact, Facts } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { bringIn } from "../live/threads";
import { Commit } from "./Commit";
import { canAskAgain, wordsOf } from "./result";
import { useSending } from "./sending";
import "./result.css";

interface ChipProps {
  result: ResultOfThread;
  project: Project;
}

/** What became of the result of a closed thread, in a few words. */
export function ResultChip({ result, project }: ChipProps) {
  const { look, short } = wordsOf(result, project);
  return <Chip look={look}>{short}</Chip>;
}

interface Props {
  thread: Thread;
  project: Project;
}

/**
 * What became of the result of a closed thread, beside its runs.
 *
 * A thread that is open has no result yet. A thread that was closed before the
 * server kept this says nothing, and so does this part.
 */
export function ThreadResult({ thread, project }: Props) {
  const result = thread.result;
  // A project without a repository has no start that could hold the work.
  if (result == null || project.repository === null) return null;
  const { long } = wordsOf(result, project);
  return (
    <section aria-label="Result of the thread">
      <h2>Result of the thread</h2>
      <p className="resultline">
        <ResultChip result={result} project={project} />
      </p>
      <p className="resultwords">{long}</p>
      {result.state === "brought_in" && <Where result={result} />}
      {canAskAgain(result) && <AskAgain threadId={thread.id} />}
    </section>
  );
}

/** Where the work lies now, for a person who looks for it in the repository. */
function Where({ result }: { result: ResultOfThread }) {
  if (result.start_branch === null && result.commit === null) return null;
  return (
    <Facts>
      {result.start_branch !== null && (
        <Fact name="Start">
          <code className="branch">{result.start_branch}</code>
        </Fact>
      )}
      {result.commit !== null && (
        <Fact name="Commit">
          <Commit name={result.commit} />
        </Fact>
      )}
    </Facts>
  );
}

/** The button that asks a worker again to bring the result in. */
function AskAgain({ threadId }: { threadId: string }) {
  const { sending, failed, send } = useSending();
  return (
    <>
      <Button
        small
        disabled={sending}
        onClick={() => {
          void send(() => bringIn(threadId));
        }}
      >
        Ask again
      </Button>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}
