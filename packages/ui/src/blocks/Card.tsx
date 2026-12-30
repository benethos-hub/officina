import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

import "./card.css";

interface Props {
  title: string;
  /** What stands in the line of the title: a small button, a state. */
  tools?: ReactNode;
  /** For something that is not there yet. */
  dashed?: boolean;
  /** A link led to this card. It is in sight and takes the focus. */
  led?: boolean;
  children: ReactNode;
}

/** A card under a title of its own, as one part of the settings. */
export function Card({ title, tools, dashed = false, led = false, children }: Props) {
  const card = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!led) return;
    card.current?.focus({ preventScroll: true });
    card.current?.scrollIntoView({ block: "start" });
  }, [led]);
  return (
    <section
      ref={card}
      className={dashed ? "card pad dashed" : "card pad"}
      aria-label={title}
      tabIndex={led ? -1 : undefined}
    >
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
export function Facts({ children }: { children: ReactNode }) {
  return <dl className="facts">{children}</dl>;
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
