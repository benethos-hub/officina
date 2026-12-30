import type { PointPage, Project } from "../api/types";
import { Count } from "../blocks/Chip";
import { Meter } from "../blocks/Meter";
import { None, Section } from "../blocks/Page";
import { Unfolds } from "../blocks/Unfold";
import { isSearch } from "../live/memory";
import type { PointFilter } from "../live/memory";
import "./memory.css";
import { PagesOfPoints } from "./PagesOfPoints";

interface Props {
  project: Project;
  filter: PointFilter;
  /** The first page of all entries in use, also of the pinned ones. */
  page: PointPage;
  /** The first page of the pinned ones alone. Null while it loads or without one. */
  pins: PointPage | null;
  /** What stands there without an entry. */
  none: string;
}

/** The entries that agents read: those that go along, and those that they look up. */
export function EntriesInUse({ project, filter, page, pins, none }: Props) {
  const { pinned_characters: used, by_state: all } = page;
  const most = project.pinned_size ?? 0;
  if (used > 0 && pins === null) {
    return (
      <Section title="Entries" bare>
        <None>The entries are loading.</None>
      </Section>
    );
  }
  const pinned = used > 0 ? (pins?.by_state.in_use ?? 0) : 0;
  const others = all.in_use - pinned;
  const isEmpty = pinned === 0 && others <= 0;
  // Another filter begins with its first page again.
  const key = JSON.stringify(filter);
  return (
    <>
      {isEmpty && (
        <Section title="Entries" bare>
          <None>{none}</None>
        </Section>
      )}
      {pins !== null && pinned > 0 && (
        <Section
          title="Goes along with every task"
          mark={<Count of={pinned} />}
          tools={
            <Meter label="Used by the pinned entries" used={used} most={most}>
              {used.toLocaleString()} of {most.toLocaleString()} characters
            </Meter>
          }
        >
          <p className="hint onpage">
            Pinned entries. An agent gets them whole when it begins, if it reads the memory of the
            project.
          </p>
          <Unfolds label="Pinned entries" whole={isSearch(filter)}>
            <PagesOfPoints
              key={key}
              project={project}
              filter={{ ...filter, pinned: true }}
              page={pins}
              isElsewhere={() => false}
            />
          </Unfolds>
        </Section>
      )}
      {others > 0 && (
        <Section title="Looked up when needed" mark={<Count of={others} />}>
          <p className="hint onpage">
            The agents of every thread can look these up. They find them by their words.
          </p>
          <Unfolds label="Entries" whole={isSearch(filter)}>
            <PagesOfPoints
              key={key}
              project={project}
              filter={filter}
              page={page}
              isElsewhere={(point) => point.pinned}
            />
          </Unfolds>
        </Section>
      )}
    </>
  );
}
