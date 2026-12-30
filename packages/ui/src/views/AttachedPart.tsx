import type { ReactNode } from "react";

import { Card } from "../blocks/Card";
import { None, Section } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import "./files.css";

/** What the page tells each of its parts. */
export interface PartProps<One> {
  projectId: string;
  /** Those that fit what a person looks for. Left out while they load. */
  fitting: One[] | undefined;
  /** All that there are, since a name stands there once. */
  all: One[];
  /** A person looks for something. */
  searching: boolean;
  /** The form for a new one is open. */
  adding: boolean;
  /** Close the form. */
  close: () => void;
}

interface Props {
  title: string;
  /** What belongs there and who reads it. */
  hint: ReactNode;
  /** The form for a new one, while it is open. */
  form?: { title: string; fields: ReactNode } | false;
  /** What stands in the place of the rows when there are none. */
  none?: string | undefined;
  /** The rows. */
  children?: ReactNode[] | undefined;
}

/** One part of what is attached to a project. The bar above says which one it is. */
export function AttachedPart({ title, hint, form = false, none, children = [] }: Props) {
  return (
    <Section title={title} bare>
      <p className="hint onpage">{hint}</p>
      {form !== false && <Card title={form.title}>{form.fields}</Card>}
      {children.length > 0 && <Rows label={title}>{children}</Rows>}
      {children.length === 0 && none !== undefined && form === false && <None>{none}</None>}
    </Section>
  );
}
