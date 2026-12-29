import type { Run, Thread, ThreadStanding } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";

const WORDS: Record<ThreadStanding, [Look, string]> = {
  asks: ["wait", "asks"],
  held: ["bad", "held"],
  working: ["run", "running"],
  closed: ["idle", "closed"],
  new: ["idle", "new"],
  failed: ["bad", "failed"],
  stopped: ["idle", "stopped"],
  finished: ["ok", "up to date"],
};

/** How a thread stands, as the server says it. */
export function StandingChip({ standing }: { standing: ThreadStanding }) {
  const [look, words] = WORDS[standing];
  return <Chip look={look}>{words}</Chip>;
}

interface Props {
  thread: Thread;
  /** The runs of the thread, in any order. */
  runs: Run[];
  /** One of its agents waits for a person. */
  asks: boolean;
}

/**
 * How a thread stands, on a page that has its runs. What needs a person comes
 * first. It is the rule by which the server names the standing of a thread.
 */
export function ThreadChip(props: Props) {
  return <StandingChip standing={standingOf(props)} />;
}

function standingOf({ thread, runs, asks }: Props): ThreadStanding {
  if (asks) return "asks";
  if (thread.held_by !== null) return "held";
  if (runs.some((run) => run.state === "running" || run.state === "opened")) {
    return "working";
  }
  if (thread.state === "closed") return "closed";
  const [last] = runs
    .filter((run) => run.state !== "waiting")
    .sort((one, other) => (other.place ?? 0) - (one.place ?? 0));
  if (last === undefined) return "new";
  if (last.state === "failed" || last.state === "stopped") return last.state;
  return "finished";
}
