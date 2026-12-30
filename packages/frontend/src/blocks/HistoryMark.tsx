import type { ReactNode } from "react";

import "./card.css";
import "./historymark.css";

interface Props {
  /** What happened to the history, and to whose. */
  title: ReactNode;
  /** The sizes and the time, in smaller letters. */
  about: ReactNode;
  /** Open from the start. */
  open?: boolean;
  /** What stands in the mark: the summary and how it came about. */
  children: ReactNode;
}

/**
 * A mark across a history. What came before stays above it. It opens to the summary
 * with which the work goes on below.
 */
export function HistoryMark({ title, about, open = false, children }: Props) {
  return (
    <details className="historymark" open={open}>
      <summary>
        <span className="said-at-mark">
          <b>{title}</b> <small>{about}</small>
        </span>
      </summary>
      <div className="card pad inmark">{children}</div>
    </details>
  );
}
