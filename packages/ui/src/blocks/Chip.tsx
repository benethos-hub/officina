import type { ReactNode } from "react";

import "./chip.css";

export type Look = "ok" | "bad" | "wait" | "run" | "idle";

/**
 * A small mark that says how something stands.
 *
 * It is no button. It has no frame and does not answer to the mouse.
 */
export function Chip({ look, children }: { look: Look; children: ReactNode }) {
  return <span className={`chip ${look}`}>{children}</span>;
}
