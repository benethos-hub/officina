import { Fragment } from "react";
import type { ReactNode } from "react";

import { useOwnFocus } from "./ownFocus";
import type { Step } from "./PageHead";
import "./card.css";
import "./ask.css";

interface Props {
  /** What the card is, for a screen reader. */
  label: string;
  /** The way to what asks, as project, thread and run. Left out on their own pages. */
  way?: Step[];
  /** Who asks and since when. */
  since?: ReactNode;
  /**
   * Put the card away. For a question that a person opened. It takes the focus then,
   * and the Escape key puts it away too.
   */
  putAway?: () => void;
  /** The question or the command, and the field or the buttons to answer it. */
  children: ReactNode;
}

/**
 * The card for something that waits for a person: a result to confirm, a question
 * or a command. A person answers in the card, on whichever page it stands.
 */
export function Ask({ label, way, since, putAway, children }: Props) {
  const opened = putAway !== undefined;
  const own = useOwnFocus<HTMLElement>(opened);
  return (
    <article
      ref={own}
      className="card ask"
      aria-label={label}
      tabIndex={opened ? -1 : undefined}
      onKeyDown={(pressed) => {
        if (pressed.key === "Escape") putAway?.();
      }}
    >
      {(way !== undefined || since !== undefined) && (
        <p className="from">
          {way !== undefined && (
            <span className="way">
              {way.map(({ label: name, address }, index) => (
                <Fragment key={address ?? name}>
                  {index > 0 && " / "}
                  {address === undefined ? name : <a href={address}>{name}</a>}
                </Fragment>
              ))}
            </span>
          )}
          {since !== undefined && <span className="since">{since}</span>}
        </p>
      )}
      {children}
    </article>
  );
}
