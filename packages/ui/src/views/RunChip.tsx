import type { RunState } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";

const LOOK: Record<RunState, Look> = {
  waiting: "idle",
  opened: "idle",
  running: "run",
  finished: "ok",
  failed: "bad",
  stopped: "idle",
};

/**
 * The state of a run. One that has not begun is in line. "Waiting" is the word
 * for what waits for a person.
 */
export function RunChip({ state }: { state: RunState }) {
  return <Chip look={LOOK[state]}>{state === "waiting" ? "in line" : state}</Chip>;
}
