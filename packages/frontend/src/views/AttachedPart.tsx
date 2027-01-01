import type { ReactNode } from "react";

import { Card } from "../blocks/Card";
import { SearchField } from "../blocks/Filters";
import { Link } from "../blocks/Link";
import { LongList } from "../blocks/LongList";
import type { SoFar } from "../blocks/LongList";
import { None, Section, Sheet, Tools } from "../blocks/Page";
import { Rows } from "../blocks/Rows";
import { useCountOfFitting } from "../live/files";
import { attachmentsAddress } from "./address";
import type { Attached } from "./address";
import { WORDS, sayMany } from "./attached";
import "./files.css";

/** What the head tells the page below it, whichever of the two that is. */
export interface Shared {
  projectId: string;
  /** What a person looks for. The words go along from one page to the next. */
  words: string;
  search: (words: string) => void;
  /** How many links fit these words. They come with the project. */
  fitting: Record<Exclude<Attached, "files">, number>;
  /** Nobody knows which files a person put on a disk. */
  onDisk: boolean;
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
  /** The server does not know this list. */
  unknown?: boolean;
  /** What narrows the list beside the search, at the end of the bar. */
  filters?: ReactNode;
  /** Of a list that comes in parts, how much of it a person asked for and how many fit. */
  long?: { soFar: SoFar; of: number } | undefined;
  /** The form for a new one. */
  form: ReactNode;
  /** What stands below the list. */
  below?: ReactNode;
  /** The rows that fit. */
  children: ReactNode[];
}

/** One page of the attachments below its head: its search, its form and its rows. */
export function AttachedPart(props: Props) {
  const { part, shared, hint, count, unknown = false, filters, long, form, below, children } = props;
  const { page, one } = WORDS[part];
  const { words, search, adding } = shared;
  const rows = <Rows label={page}>{children}</Rows>;
  return (
    <>
      {count !== undefined && count > 0 && (
        <Tools slim>
          <SearchField label={`Find a ${one}`} words={words} change={search} />
          {filters}
        </Tools>
      )}
      <Sheet slim>
        <Section title={page} bare>
          <p className="hint onpage">{hint}</p>
          {adding && <Card title={`A new ${one}`}>{form}</Card>}
          {children.length > 0 &&
            (long === undefined ? (
              rows
            ) : (
              <LongList soFar={long.soFar} shown={children.length} of={long.of}>
                {rows}
              </LongList>
            ))}
          {/* The form stands in the place of these words. */}
          {children.length === 0 && !adding && (
            <None>
              {count === undefined &&
                (unknown
                  ? `The server is older than this page. The ${one}s stand here once it is as new.`
                  : `The ${one}s are loading.`)}
              {count === 0 && `No ${one} yet.`}
              {count !== undefined && count > 0 && (
                <>
                  No {one} fits.
                  {words.trim() !== "" && <Elsewhere part={part} shared={shared} />}
                </>
              )}
            </None>
          )}
          {below}
        </Section>
      </Sheet>
    </>
  );
}

/** Says at the end of an empty line what fits on the other page, and leads there. */
function Elsewhere({ part, shared }: Pick<Props, "part" | "shared">) {
  const { projectId, words, fitting, onDisk } = shared;
  // The files come in parts. So the server says how many of all of them fit.
  const asks = part !== "files" && !onDisk;
  const files = useCountOfFitting(projectId, asks ? words.trim() : null);
  const other: Attached = part === "files" ? "links" : "files";
  const count = other === "files" ? (files ?? 0) : fitting.links;
  if (count === 0) return null;
  return (
    <>
      {" "}
      <Link href={attachmentsAddress(projectId, other)}>{sayMany(count, other)}</Link>
      {count === 1 ? " does." : " do."}
    </>
  );
}
