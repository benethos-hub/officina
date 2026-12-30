import type { ReactNode } from "react";

import "./button.css";
import "./unseen.css";

interface WayPastProps {
  /** Give the focus to what comes behind the part. */
  go: () => void;
  children: ReactNode;
}

/**
 * The way past what every page begins with, as the bar. It shows when the Tab key
 * reaches it.
 */
export function WayPast({ go, children }: WayPastProps) {
  return (
    <button type="button" className="btn unseen" onClick={go}>
      {children}
    </button>
  );
}

/** Words for a screen reader alone. It says them when they change. */
export function Spoken({ children }: { children: string }) {
  return (
    <p className="unseen" role="status">
      {children}
    </p>
  );
}
