import type { ReactNode } from "react";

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
  /** What stands in the line of the title: a count, filters, a button. */
  tools?: ReactNode;
}

/** A part of a sheet under a title of its own. */
export function Section({ title, tools, children }: SectionProps) {
  return (
    <section aria-label={title}>
      <div className="sechead">
        <h2>{title}</h2>
        {tools}
      </div>
      {children}
    </section>
  );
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

/**
 * The two columns beside the timeline of a run. In a narrow window they stand
 * above each other and scroll as one.
 */
export function Sides({ children }: Children) {
  return <div className="sides">{children}</div>;
}
