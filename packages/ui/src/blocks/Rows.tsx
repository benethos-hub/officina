import type { ReactNode } from "react";

import "./card.css";
import "./rows.css";

interface RowsProps {
  /** What the list holds, for a screen reader. */
  label: string;
  /** The rows have no state, only a title and a time. */
  plain?: boolean;
  children: ReactNode;
}

/**
 * A list of rows that lead somewhere. Title, state and time stand at the same
 * place in every list.
 */
export function Rows({ label, plain = false, children }: RowsProps) {
  return (
    <ul className={plain ? "card lines plain" : "card lines"} aria-label={label}>
      {children}
    </ul>
  );
}

interface RowProps {
  href: string;
  title: ReactNode;
  /** A line below the title. */
  about?: ReactNode;
  /** How it stands, as a chip. A plain list has none. */
  state?: ReactNode;
  /** A time, at the right. */
  when?: ReactNode;
}

/** One row. All of it is the link, and a small arrow at its end says so. */
export function Row({ href, title, about, state, when }: RowProps) {
  return (
    <li>
      <a className="line" href={href}>
        <span className="what">
          {title}
          {about !== undefined && <small className="about">{about}</small>}
        </span>
        {state !== undefined && <span className="mark">{state}</span>}
        <small className="when">{when}</small>
      </a>
    </li>
  );
}

interface EntryProps {
  title: ReactNode;
  /** A line below the title. */
  about?: ReactNode;
  /** A size or a time, before the tools. */
  when?: ReactNode;
  /** What can be done with it: small buttons and links. */
  tools?: ReactNode;
  /** What stands below the row while a person looks at it or is asked. */
  children?: ReactNode;
}

/**
 * One row that leads nowhere as a whole. What can be done with it stands at
 * its end, and it has no arrow.
 */
export function Entry({ title, about, when, tools, children }: EntryProps) {
  return (
    <li className="entry">
      <div className="entryline">
        <span className="what">
          {title}
          {about !== undefined && <small className="about">{about}</small>}
        </span>
        {when !== undefined && <small className="when">{when}</small>}
        {tools !== undefined && <span className="entrytools">{tools}</span>}
      </div>
      {children !== undefined && children !== null && children !== false && (
        <div className="below">{children}</div>
      )}
    </li>
  );
}

/** The last row of a list that shows a part of itself: it shows more. */
export function More({ show, children }: { show: () => void; children: ReactNode }) {
  return (
    <li>
      <button type="button" className="line more" onClick={show}>
        {children}
      </button>
    </li>
  );
}

interface TileProps {
  href: string;
  title: string;
  /** How it stands, as a chip. */
  state?: ReactNode;
  about?: ReactNode;
  /** The last line, as what works in it. */
  foot?: ReactNode;
  /** For something that is put away, as an archived project. */
  quiet?: boolean;
}

/** A tile for a project. All of it is the link. */
export function Tile({ href, title, state, about, foot, quiet = false }: TileProps) {
  return (
    <a className={quiet ? "card tile quiet" : "card tile"} href={href}>
      <span className="tilehead">
        <h3>{title}</h3>
        {state}
      </span>
      {about !== undefined && <p>{about}</p>}
      <small>{foot}</small>
    </a>
  );
}

/** The tiles side by side, as many as fit. */
export function Tiles({ children }: { children: ReactNode }) {
  return <div className="tiles">{children}</div>;
}
