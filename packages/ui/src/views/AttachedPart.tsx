import { useState } from "react";
import type { ReactNode } from "react";

import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Count } from "../blocks/Chip";
import { None, Section } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import "./files.css";

interface Props {
  title: string;
  /** What belongs there and who reads it. */
  hint: ReactNode;
  /** What a person adds, in a word and with its form. Left out where nobody can add one. */
  adds?: { what: string; form: (close: () => void) => ReactNode };
  /** The project has as many of them as it can have. */
  isFull?: boolean;
  /** How many rows there are. */
  count: number;
  /** What stands in the place of the rows when there are none. */
  none?: string;
  /** The words that a person looks for. A part in which nothing fits is left out. */
  words: string;
  /** The rows. */
  children?: ReactNode;
}

/** One part of what is attached to a project, with a button that adds something to it. */
export function AttachedPart(props: Props) {
  const { title, hint, adds, isFull = false, count, none, words, children } = props;
  const [adding, setAdding] = useState(false);
  const isOpen = adding && adds !== undefined;
  // A search does not take away what a person writes in the form.
  if (words.trim() !== "" && count === 0 && !isOpen) return null;
  return (
    <Section
      title={title}
      mark={count > 0 && <Count of={count} />}
      tools={
        adds !== undefined &&
        !isFull && (
          <Button
            small
            aria-expanded={adding}
            onClick={() => {
              setAdding(!adding);
            }}
          >
            Add a {adds.what}
          </Button>
        )
      }
    >
      <p className="hint onpage">
        {hint}
        {isFull && ` The project has as many ${title.toLowerCase()} as it can have.`}
      </p>
      {isOpen && (
        <Card title={`A new ${adds.what}`}>
          {adds.form(() => {
            setAdding(false);
          })}
        </Card>
      )}
      {count > 0 && <Rows label={title}>{children}</Rows>}
      {count === 0 && none !== undefined && !isOpen && <None>{none}</None>}
    </Section>
  );
}
