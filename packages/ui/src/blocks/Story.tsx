import type { ReactNode } from "react";

import "./story.css";

/** What happened to something, from its beginning to now. A line joins the steps. */
export function Story({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ol className="story" aria-label={label}>
      {children}
    </ol>
  );
}

interface StepProps {
  /** What happened, and who did it. */
  what: ReactNode;
  when?: ReactNode;
  /** A small button, as to take the newest step back. */
  tools?: ReactNode;
  /** What was said or written with it. */
  children?: ReactNode;
}

/** One step of it. */
export function StoryStep({ what, when, tools, children }: StepProps) {
  return (
    <li>
      <span className="step">
        <span>{what}</span>
        {when !== undefined && <small>{when}</small>}
        {tools}
      </span>
      {children}
    </li>
  );
}
