import type { Run, Thread } from "../api/types";
import { Chip } from "../blocks/Chip";
import { RunChip } from "./RunChip";

interface Props {
  thread: Thread;
  /** The runs of the thread, in any order. */
  runs: Run[];
  /** One of its agents waits for a person. */
  asks: boolean;
}

/** How a thread stands. What needs a person comes first. */
export function ThreadChip({ thread, runs, asks }: Props) {
  if (asks) return <Chip look="wait">asks</Chip>;
  if (thread.held_by !== null) return <Chip look="bad">held</Chip>;
  if (runs.some((run) => run.state === "running" || run.state === "opened")) {
    return <Chip look="run">running</Chip>;
  }
  if (thread.state === "closed") return <Chip look="idle">closed</Chip>;
  const [last] = runs
    .filter((run) => run.state !== "waiting")
    .sort((one, other) => (other.place ?? 0) - (one.place ?? 0));
  if (last === undefined) return <Chip look="idle">new</Chip>;
  if (last.state !== "finished") return <RunChip state={last.state} />;
  return <Chip look="ok">up to date</Chip>;
}
