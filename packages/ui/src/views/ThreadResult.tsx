import type { Project, ResultOfThread, RunOfThread, Thread } from "../api/types";
import { Button } from "../blocks/Button";
import { Fact, Facts } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Link } from "../blocks/Link";
import { bringIn } from "../live/threads";
import { runAddress } from "./address";
import { Commit } from "./Commit";
import { leftWork, wayIn, wordsOf } from "./result";
import { useSending } from "./sending";
import "./result.css";
import "./turn.css";

interface ChipProps {
  thread: Pick<Thread, "state" | "result">;
  project: Project;
  /** A run of the thread left work. */
  left: boolean;
}

/** What became of the result of a thread, in a few words. */
export function ResultChip({ thread, project, left }: ChipProps) {
  const words = wordsOf({ ...thread, left }, project);
  return words !== null && <Chip look={words.look}>{words.short}</Chip>;
}

interface Props {
  thread: Thread;
  project: Project;
  /** The runs of the thread in the order of its line. */
  runs: RunOfThread[];
}

/**
 * What became of the result of a thread, beside its runs. An open thread has none,
 * unless its result stayed out.
 */
export function ThreadResult({ thread, project, runs }: Props) {
  const left = leftWork(runs);
  const words = wordsOf({ ...thread, left }, project);
  if (words === null) return null;
  const { result } = thread;
  const way = wayIn({ ...thread, left }, project);
  // The server enters runs into a thread for this alone.
  const joining = runs.findLast((run) => run.entered_by === "server");
  return (
    <section aria-label="Result of the thread">
      <h2>Result of the thread</h2>
      <p className="resultline">
        <ResultChip thread={thread} project={project} left={left} />
      </p>
      <p className="resultwords">{words.long}</p>
      {result?.state === "joining" && joining !== undefined && <InRun run={joining} />}
      {result?.state === "brought_in" && <Where result={result} />}
      {result?.said != null && <AgentSays said={result.said} run={joining} />}
      {way !== null && (
        <Ask threadId={thread.id} button={way.button} follows={way.follows} />
      )}
    </section>
  );
}

/** From here on the words of an agent are folded. */
const LONG = 300;

/** Why it did not work, in the words of the agent. */
function AgentSays({ said, run }: { said: string; run: RunOfThread | undefined }) {
  return (
    <Fold summary="What the agent said" open={said.length <= LONG}>
      <p className="quoted">{said}</p>
      {run !== undefined && <InRun run={run} />}
    </Fold>
  );
}

function InRun({ run }: { run: RunOfThread }) {
  return (
    <p className="hint">
      It is <Link href={runAddress(run.id)}>run {run.place}</Link> of this thread.
    </p>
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

interface AskProps {
  threadId: string;
  button: string;
  /** What follows from it. */
  follows: string | undefined;
}

/** The button that brings the result in, for the first time or once more. */
function Ask({ threadId, button, follows }: AskProps) {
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
        {button}
      </Button>
      {follows !== undefined && <p className="hint">{follows}</p>}
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}
