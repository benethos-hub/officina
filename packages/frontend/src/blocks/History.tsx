import type { ReactNode } from "react";

import { useStayAtEnd } from "./stayAtEnd";
import "./history.css";

interface Children {
  children: ReactNode;
}

/** The column of a history: what scrolls, and below it what stays. */
export function Talk({ children }: Children) {
  return <div className="talk">{children}</div>;
}

/**
 * The part that scrolls. It opens at its end and stays there while it grows,
 * until a person scrolls up.
 */
export function History({ label, children }: Children & { label: string }) {
  const entries = useStayAtEnd();
  return (
    <div className="history" role="log" aria-label={label}>
      <div className="entries" ref={entries}>
        {children}
      </div>
    </div>
  );
}

interface SaidProps extends Children {
  /** `mine` is what a person wrote. It stands on the right, all else on the left. */
  side: "mine" | "theirs";
  /** Who said it and when. */
  who: ReactNode;
}

/** A text that someone entered: a task or a message. */
export function Said({ side, who, children }: SaidProps) {
  return (
    <div className={`said ${side}`}>
      <small>{who}</small>
      {children}
    </div>
  );
}

/** What waits for a person on this page. It stands above the field, in sight. */
export function Pinned({ label, children }: Children & { label: string }) {
  return (
    <section className="pinned" aria-label={label}>
      {children}
    </section>
  );
}

interface NoFieldProps {
  children: ReactNode;
  /** What a person can do about it, such as a button. */
  way?: ReactNode;
}

/** A line in place of the field, where nothing can be written. */
export function NoField({ children, way = false }: NoFieldProps) {
  if (way === false) return <p className="nofield">{children}</p>;
  return (
    <div className="nofield">
      <p>{children}</p>
      {way}
    </div>
  );
}
