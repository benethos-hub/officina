import type {
  PointPage,
  Project,
  ResultOfThread,
  RunOfThread,
  Thread,
} from "../api/types";
import { Button } from "../blocks/Button";
import { Fact, Facts } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { Fold } from "../blocks/Fold";
import { Link, LinkOutside } from "../blocks/Link";
import { bringIn } from "../live/threads";
import { useMay } from "./access";
import { runAddress } from "./address";
import { Commit } from "./Commit";
import { showHidden } from "./hidden";
import { usePersons } from "./persons";
import { leftWork, wayIn, wordsOf } from "./result";
import { useSending } from "./sending";
import { StillInUse } from "./StillInUse";
import { runsSince, whereItWent } from "./takenBefore";
import "./result.css";
import "./turn.css";

interface ChipProps {
  thread: Pick<Thread, "state" | "result" | "taken_before">;
  project: Project;
  /** A run of the thread left work that no earlier result counts for. */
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
  /** What the project made from the points of the thread. */
  entries: PointPage | null;
}

/**
 * What became of the result of a thread, beside its runs. An open thread has none,
 * unless its result stayed out or was taken before somebody opened the thread again.
 */
export function ThreadResult({ thread, project, runs, entries }: Props) {
  const { first } = usePersons();
  const left = leftWork(runsSince(thread, runs));
  const words = wordsOf({ ...thread, left }, project);
  if (words === null) return null;
  const { result, taken_before: before } = thread;
  // Null when the coordinator took it, and when nobody knows who did.
  const taker = result?.confirmed_by_user ?? null;
  const way = wayIn({ ...thread, left }, project);
  // The last one that the server entered to bring the result in.
  const run = runs.findLast((one) => one.purpose != null);
  return (
    <section aria-label="Result of the thread">
      <h2>Result of the thread</h2>
      <p className="resultline">
        <ResultChip thread={thread} project={project} left={left} />
      </p>
      <p className="resultwords">{words.long}</p>
      {taker !== null && <p className="hint">{first(taker)} took the result.</p>}
      {/* The server says it at each entry of such a thread. */}
      {entries?.points.some((one) => one.work_missing === "given_up") === true && (
        <p className="hint">
          <StillInUse thread={thread} entries={entries} />
        </p>
      )}
      {result?.request_to_merge != null && <ToRequest made={result.request_to_merge} />}
      {(result?.state === "joining" || result?.state === "requesting") && run !== undefined && (
        <p className="hint">
          {run.purpose === "check"
            ? "A second agent checks the work in "
            : "The agent works in "}
          <ToRun run={run} /> of this thread.
        </p>
      )}
      {result?.state === "brought_in" && <Where result={result} />}
      {result?.said != null && <AgentSays said={result.said} run={run} />}
      {way !== null && (
        <Ask threadId={thread.id} button={way.button} follows={way.follows} />
      )}
      {before != null && <TakenBefore before={before} runs={runs} now={result} />}
    </section>
  );
}

interface BeforeProps {
  before: ResultOfThread;
  runs: RunOfThread[];
  /** The result of now, when there is one. */
  now: ResultOfThread | null;
}

/** What was taken before somebody opened the thread again, by whom and where it is. */
function TakenBefore({ before, runs, now }: BeforeProps) {
  const { first } = usePersons();
  const taker = before.confirmed_by_user ?? null;
  const run = runs.find((one) => one.place === before.counts_to);
  const upTo = run !== undefined && (
    <>
      {" "}
      up to <ToRun run={run} />
    </>
  );
  const made = before.request_to_merge ?? null;
  return (
    <>
      <p className="hint">
        {taker === null ? (
          <>The result{upTo} was taken before.</>
        ) : (
          <>
            {first(taker)} took the result{upTo}.
          </>
        )}{" "}
        {whereItWent(before)}
      </p>
      {/* Further work can go to the same one. */}
      {made !== null && made.number !== now?.request_to_merge?.number && (
        <ToRequest made={made} />
      )}
    </>
  );
}

type Made = NonNullable<ResultOfThread["request_to_merge"]>;

/**
 * The way to a request to merge. Nobody looks what became of it there, so the page does
 * not say that it is open.
 */
function ToRequest({ made: { number, address } }: { made: Made }) {
  const words = `Request to merge ${String(number)}`;
  return (
    <p className="resultwords">
      {/^https?:\/\//i.test(address) ? (
        <LinkOutside href={address} title={showHidden(address)}>
          {words}
        </LinkOutside>
      ) : (
        words
      )}
    </p>
  );
}

/** From here on the words of an agent are folded. */
const LONG = 300;

/** Why it did not work, in the words of the agent. `run` is the one it said that in. */
export function AgentSays({ said, run }: { said: string; run?: RunOfThread | undefined }) {
  return (
    <Fold summary="What the agent said" open={said.length <= LONG}>
      <p className="quoted">{said}</p>
      {run !== undefined && (
        <p className="hint">
          From <ToRun run={run} /> of this thread.
        </p>
      )}
    </Fold>
  );
}

function ToRun({ run }: { run: RunOfThread }) {
  return <Link href={runAddress(run.id)}>run {run.place}</Link>;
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
  follows: string;
}

/** The button that brings the result in, for the first time or once more. */
function Ask({ threadId, button, follows }: AskProps) {
  const { sending, failed, send } = useSending();
  // The button and what follows from it.
  if (!useMay("operate")) return null;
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
      <p className="hint">{follows}</p>
      {failed !== null && <p role="alert">{failed}</p>}
    </>
  );
}
