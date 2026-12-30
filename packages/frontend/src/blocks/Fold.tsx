import { useState } from "react";
import type { ReactNode } from "react";

import "./fold.css";

interface Props {
  /** The line that stays. A click on it opens and closes the rest. */
  summary: ReactNode;
  children: ReactNode;
  /** Open from the start. */
  open?: boolean;
  /** What folds has to be loaded. It is made when the part opens for the first time. */
  onDemand?: boolean;
}

/** A part that folds. Its arrow turns when it opens. */
export function Fold({ summary, children, open = false, onDemand = false }: Props) {
  const [wasOpened, setWasOpened] = useState(false);
  return (
    <details
      className="fold"
      open={open}
      onToggle={(toggled) => {
        if (toggled.currentTarget.open) setWasOpened(true);
      }}
    >
      <summary>{summary}</summary>
      {(!onDemand || wasOpened || open) && <div className="folded">{children}</div>}
    </details>
  );
}
