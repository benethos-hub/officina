import type { ReactNode } from "react";

import { useLed } from "./led";
import "./page.css";

interface Children {
  children: ReactNode;
}

/** A page: a head that stays, and below it the part that scrolls. */
export function Page({ children }: Children) {
  return <section className="page">{children}</section>;
}

/** The filters of a list. They stay with the head. */
export function Tools({ children, slim = false }: Children & { slim?: boolean }) {
  return <div className={slim ? "tools slim" : "tools"}>{children}</div>;
}

/**
 * The part of a page of lists that scrolls. `slim` is for cards that are read,
 * as the settings of a project.
 */
export function Sheet({ children, slim = false }: Children & { slim?: boolean }) {
  return <div className={slim ? "sheet slim" : "sheet"}>{children}</div>;
}

interface SectionProps extends Children {
  title: string;
  /** A count beside the title. */
  mark?: ReactNode;
  /** What stands in the line of the title: filters, a button. */
  tools?: ReactNode;
  /** Do not show the title. The head of the page says what the part is. */
  bare?: boolean;
  /** A link led to this part. It is in sight and takes the focus. */
  led?: boolean;
}

/** A part of a sheet under a title of its own. */
export function Section(props: SectionProps) {
  const { title, mark, tools, bare = false, led = false, children } = props;
  const part = useLed<HTMLElement>(led);
  return (
    <section ref={part} aria-label={title} tabIndex={led ? -1 : undefined}>
      {!bare && (
        <div className="sechead">
          <h2>
            {title}
            {mark !== undefined && mark !== false && <> {mark}</>}
          </h2>
          {tools}
        </div>
      )}
      {children}
    </section>
  );
}

/** Says that a list is empty, or that nothing fits its filters. */
export function None({ children }: Children) {
  return <p className="none">{children}</p>;
}

/**
 * A history with a column beside it. `three` is the page of a run, with a column
 * on each side.
 */
export function Columns({ children, three = false }: Children & { three?: boolean }) {
  return <div className={three ? "columns three" : "columns"}>{children}</div>;
}

interface BesideProps extends Children {
  /** What the column holds, for a screen reader. */
  label: string;
  /** On the left of the history. */
  left?: boolean;
}

/**
 * A column beside a history. It stays, and scrolls for itself when it is higher
 * than the page.
 */
export function Beside({ label, left = false, children }: BesideProps) {
  return (
    <aside className={left ? "beside left" : "beside"} aria-label={label}>
      {children}
    </aside>
  );
}

interface BesideRowProps {
  href: string;
  title: ReactNode;
  /** How it stands, as a chip. */
  state?: ReactNode;
}

/** A row in a column beside a history. It leads to a page. */
export function BesideRow({ href, title, state }: BesideRowProps) {
  return (
    <a className="row" href={href}>
      <span>{title}</span>
      {state}
    </a>
  );
}

/**
 * The two columns beside the timeline of a run. In a narrow window they stand
 * above each other and scroll as one.
 */
export function Sides({ children }: Children) {
  return <div className="sides">{children}</div>;
}
