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

/** The state of a run. */
export function RunChip({ state }: { state: RunState }) {
  return <Chip look={LOOK[state]}>{state}</Chip>;
}
