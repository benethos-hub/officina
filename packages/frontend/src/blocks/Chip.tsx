import type { ReactNode } from "react";

import "./chip.css";

export type Look = "ok" | "bad" | "wait" | "run" | "idle" | "pause";

/**
 * A small mark that says how something stands.
 *
 * It is no button. It has no frame and does not answer to the mouse.
 */
export function Chip({ look, children }: { look: Look; children: ReactNode }) {
  return <span className={`chip ${look}`}>{children}</span>;
}

/** A number beside a word: how many there are. `wait` and `run` give it a colour. */
export function Count({ of, look }: { of: number; look?: "wait" | "run" }) {
  return <span className={look === undefined ? "count" : `count ${look}`}>{of}</span>;
}
