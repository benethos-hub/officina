import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";

import "./card.css";
import "./unfold.css";

interface ListProps {
  /** What the list holds, for a screen reader. */
  label: string;
  /** For the narrow column beside a history: no card, and the name above the text. */
  tight?: boolean;
  /** Closed rows are not cut. What a person looks for can stand at the end of a text. */
  whole?: boolean;
  children: ReactNode;
}

/** A list of rows that open in place. A closed row shows three lines of a long text. */
export function Unfolds({ label, tight = false, whole = false, children }: ListProps) {
  const look = tight ? "unfolds tight" : "card unfolds";
  return (
    <ul className={whole ? `${look} whole` : look} aria-label={label}>
      {children}
    </ul>
  );
}

interface RowProps {
  /** A word in front of the text that says what kind of thing the row is. */
  name?: ReactNode;
  text: ReactNode;
  /** What the thing is for, directly below the text. */
  line?: ReactNode;
  /** A line below the text. It holds no link, since the whole line opens the row. */
  about?: ReactNode;
  /** One more line below that: where the thing comes from and when. */
  from?: ReactNode;
  /** What stands at the end: a chip or a number. */
  mark?: ReactNode;
  /** Open from the start. */
  open?: boolean;
  /** A link led to this row. It is open, in sight and takes the focus. */
  led?: boolean;
  /** What stands below has to be loaded. It is made when the row opens for the first time. */
  onDemand?: boolean;
  /** What stands below the row once it is open. */
  children: ReactNode;
}

/** One row that opens in place. Its arrow turns, as at every part that folds. */
export function Unfold(props: RowProps) {
  const { name, text, line: aim, about, from, mark } = props;
  const { open = false, led = false, onDemand = false } = props;
  const [wasOpened, setWasOpened] = useState(false);
  const row = useRef<HTMLDetailsElement>(null);
  const line = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!led) return;
    // The focus alone would bring only the line into sight, and not what opened below.
    line.current?.focus({ preventScroll: true });
    row.current?.scrollIntoView({ block: "nearest" });
  }, [led]);
  return (
    <li>
      <details
        ref={row}
        className={name === undefined ? "unfold nameless" : "unfold"}
        open={open || led}
        onToggle={(toggled) => {
          if (toggled.currentTarget.open) setWasOpened(true);
        }}
      >
        <summary ref={line}>
          {name !== undefined && <span className="name">{name}</span>}
          <span className="text">
            <span className="words">{text}</span>
            {aim !== undefined && <small className="about">{aim}</small>}
            {about !== undefined && <small className="about">{about}</small>}
            {from !== undefined && <small className="about">{from}</small>}
          </span>
          {mark !== undefined && <span className="mark">{mark}</span>}
        </summary>
        {(!onDemand || wasOpened || open || led) && (
          <div className="unfolded">{props.children}</div>
        )}
      </details>
    </li>
  );
}
