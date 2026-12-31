import type { ReactNode } from "react";

import "./card.css";

interface Props {
  title: string;
  /** What stands in the line of the title: a small button, a state. */
  tools?: ReactNode;
  /** For something that is not there yet. */
  dashed?: boolean;
  children: ReactNode;
}

/** A card under a title of its own, as one part of the settings. */
export function Card({ title, tools, dashed = false, children }: Props) {
  return (
    <section className={dashed ? "card pad dashed" : "card pad"} aria-label={title}>
      <div className="cardhead">
        <h2>{title}</h2>
        {tools}
      </div>
      {children}
    </section>
  );
}

/** A text that someone wrote, with its line breaks. */
export function Written({ children }: { children: string }) {
  return <p className="written">{children}</p>;
}

/** Names and what they stand for, in two columns. */
interface FactsProps {
  /** For values that are sentences. In a narrow window each stands below its name. */
  stacks?: boolean;
  children: ReactNode;
}

export function Facts({ stacks = false, children }: FactsProps) {
  return <dl className={stacks ? "facts stacks" : "facts"}>{children}</dl>;
}

interface FactProps {
  name: string;
  /** For a long value, as the name of a branch. It stands below its name. */
  wide?: boolean;
  children: ReactNode;
}

/** One line of them. */
export function Fact({ name, wide = false, children }: FactProps) {
  const look = wide ? "wide" : undefined;
  return (
    <>
      <dt className={look}>{name}</dt>
      <dd className={look}>{children}</dd>
    </>
  );
}
