import type { ReactNode } from "react";

import "./fold.css";

interface Props {
  /** The line that stays. A click on it opens and closes the rest. */
  summary: ReactNode;
  children: ReactNode;
  /** Open from the start. */
  open?: boolean;
}

/** A part that folds. Its arrow turns when it opens. */
export function Fold({ summary, children, open = false }: Props) {
  return (
    <details className="fold" open={open}>
      <summary>{summary}</summary>
      <div className="folded">{children}</div>
    </details>
  );
}
