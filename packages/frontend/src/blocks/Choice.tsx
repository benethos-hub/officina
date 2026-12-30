import type { ReactNode } from "react";

import "./choice.css";

interface ChoicesProps {
  /** For a low place, as above a text field: a button shares a line with its hint. */
  tight?: boolean;
  children: ReactNode;
}

/** Things of which one holds, side by side. In a narrow place they stand in one column. */
export function Choices({ tight = false, children }: ChoicesProps) {
  return <div className={tight ? "choices tight" : "choices"}>{children}</div>;
}

interface ChoiceProps {
  /** Which of them it is, as "In the memory now" and "New". */
  title?: string;
  /** The `HintedButton` that picks it. The buttons of all choices stand at one height. */
  button?: ReactNode;
  children: ReactNode;
}

/** One of them. */
export function Choice({ title, button, children }: ChoiceProps) {
  return (
    <section className="choice" aria-label={title}>
      {title !== undefined && <h4>{title}</h4>}
      <div className="choicetext">{children}</div>
      {button}
    </section>
  );
}
