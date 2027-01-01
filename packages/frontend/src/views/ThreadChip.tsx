import type { Run, Thread, ThreadInPage, ThreadStanding } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";

const WORDS: Record<ThreadStanding, [Look, string]> = {
  asks: ["wait", "asks"],
  to_confirm: ["wait", "to confirm"],
  held: ["bad", "held"],
  working: ["run", "running"],
  closed: ["idle", "closed"],
  new: ["idle", "new"],
  failed: ["bad", "failed"],
  stopped: ["idle", "stopped"],
  finished: ["ok", "up to date"],
};

const OPEN_AGAIN: [Look, string] = ["idle", "open again"];
/** The standings that say how the last run of a thread ended. */
const ENDED = new Set<ThreadStanding>(["failed", "stopped", "finished"]);

const PAUSED: [Look, string] = ["wait", "paused"];

interface StandingProps {
  thread: Pick<Thread, "state" | "result">;
  standing: ThreadStanding;
  /** What waits for a person in it is a pause and no question. */
  paused?: boolean;
}

/** Say whether nothing but pauses waits for a person in a thread. */
export function isPaused(thread: Partial<ThreadInPage>): boolean {
  const { questions_waiting: questions = 0, commands_waiting: commands = 0 } = thread;
  return questions + commands === 0 && (thread.pauses_waiting ?? 0) > 0;
}

/**
 * How a thread stands, as the server says it. A thread whose result stayed out is
 * open again. Its last run was one of the server, so how that ended says nothing of
 * the thread.
 */
export function StandingChip({ thread, standing, paused = false }: StandingProps) {
  if (standing === "asks" && paused) return <Chip look={PAUSED[0]}>{PAUSED[1]}</Chip>;
  const isOpenAgain = thread.state === "open" && thread.result?.state === "beside";
  const [look, words] = isOpenAgain && ENDED.has(standing) ? OPEN_AGAIN : WORDS[standing];
  return <Chip look={look}>{words}</Chip>;
}

interface Props {
  thread: Thread;
  /** The runs of the thread, in any order. */
  runs: Run[];
  /** One of its agents waits for an answer or a verdict. */
  asks: boolean;
  /** One of them is paused until a person ends that. */
  paused: boolean;
}

/**
 * How a thread stands, on a page that has its runs. What needs a person comes
 * first. It is the rule by which the server names the standing of a thread.
 */
export function ThreadChip(props: Props) {
  return (
    <StandingChip
      thread={props.thread}
      standing={standingOf(props)}
      paused={props.paused && !props.asks}
    />
  );
}

function standingOf({ thread, runs, asks, paused }: Props): ThreadStanding {
  if (asks || paused) return "asks";
  if (thread.state === "open" && thread.checked_at != null) return "to_confirm";
  if (thread.held_by !== null) return "held";
  if (runs.some((run) => run.state === "running" || run.state === "opened")) {
    return "working";
  }
  if (thread.state === "closed") return "closed";
  const [last] = runs
    .filter((run) => run.state !== "waiting")
    .sort((one, other) => other.place - one.place);
  if (last === undefined) return "new";
  if (last.state === "failed" || last.state === "stopped") return last.state;
  return "finished";
}
