import type { ReactNode } from "react";

import type { RunState } from "../api/types";

export type Look = "ok" | "bad" | "wait" | "run" | "idle";

const LOOK: Record<RunState, Look> = {
  waiting: "idle",
  opened: "idle",
  running: "run",
  finished: "ok",
  failed: "bad",
  stopped: "idle",
};

/** A small mark that says how something stands. */
export function Chip({ look, children }: { look: Look; children: ReactNode }) {
  return <span className={`chip ${look}`}>{children}</span>;
}

/** The state of a run. */
export function RunChip({ state }: { state: RunState }) {
  return <Chip look={LOOK[state]}>{state}</Chip>;
}
