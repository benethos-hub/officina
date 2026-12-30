import { Fragment } from "react";
import type { ReactNode } from "react";

import { Card } from "../blocks/Card";
import { SearchField } from "../blocks/Filters";
import { Link } from "../blocks/Link";
import { None, Section, Sheet, Tools } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { ATTACHED, attachmentsAddress } from "./address";
import type { Attached } from "./address";
import { WORDS, sayMany } from "./attached";
import "./files.css";

/** What the head tells the page below it, whichever of the three that is. */
export interface Shared {
  projectId: string;
  /** What a person looks for. The words go along from one page to the next. */
  words: string;
  search: (words: string) => void;
  /** How many fit these words on each page. Undefined while nobody knows. */
  fitting: Record<Attached, number | undefined>;
  /** The form for a new one is open. */
  adding: boolean;
  /** Close the form. */
  close: () => void;
}

interface Props {
  part: Attached;
  shared: Shared;
  /** What belongs there and who reads it. */
  hint: ReactNode;
  /** How many there are, whatever a person looks for. Undefined while they load. */
  count: number | undefined;
  /** The form for a new one. */
  form: ReactNode;
  /** The rows that fit. */
  children: ReactNode[];
}

/** One page of the attachments below its head: its search, its form and its rows. */
export function AttachedPart({ part, shared, hint, count, form, children }: Props) {
  const { page, one } = WORDS[part];
  const { words, search, adding } = shared;
  return (
    <>
      {count !== undefined && count > 0 && (
        <Tools slim>
          <SearchField label={`Find a ${one}`} words={words} change={search} />
        </Tools>
      )}
      <Sheet slim>
        <Section title={page} bare>
          <p className="hint onpage">{hint}</p>
          {adding && <Card title={`A new ${one}`}>{form}</Card>}
          {children.length > 0 && <Rows label={page}>{children}</Rows>}
          {/* The form stands in the place of these words. */}
          {children.length === 0 && !adding && (
            <None>
              {count === undefined && `The ${one}s are loading.`}
              {count === 0 && `No ${one} yet.`}
              {count !== undefined && count > 0 && (
                <>
                  No {one} fits.
                  <Elsewhere part={part} shared={shared} />
                </>
              )}
            </None>
          )}
        </Section>
      </Sheet>
    </>
  );
}

/** Says at the end of an empty line what fits on the other two pages, and leads there. */
function Elsewhere({ part, shared }: Pick<Props, "part" | "shared">) {
  const { projectId, fitting } = shared;
  const found = ATTACHED.flatMap((kind) => {
    const count = kind === part ? 0 : (fitting[kind] ?? 0);
    return count === 0 ? [] : [{ kind, count }];
  });
  if (found.length === 0) return null;
  const isOne = found.length === 1 && found[0]?.count === 1;
  return (
    <>
      {found.map(({ kind, count }, index) => (
        <Fragment key={kind}>
          {index === 0 ? " " : " and "}
          <Link href={attachmentsAddress(projectId, kind)}>{sayMany(count, kind)}</Link>
        </Fragment>
      ))}
      {isOne ? " does." : " do."}
    </>
  );
}
