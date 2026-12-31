import type { PointPage, Project } from "../api/types";
import { Count } from "../blocks/Chip";
import type { SoFar } from "../blocks/LongList";
import { Meter } from "../blocks/Meter";
import { None, Section } from "../blocks/Page";
import type { PointFilter } from "../live/memory";
import { EntryList } from "./EntryList";
import "./memory.css";

interface Part {
  page: PointPage;
  soFar: SoFar;
}

interface Props {
  project: Project;
  filter: PointFilter;
  /** The entries that go along with every task. Undefined when none is pinned. */
  pinned?: Part | undefined;
  /** The entries that agents look up. */
  others: Part;
  /** What stands there without an entry. */
  none: string;
}

/** The entries that agents read: those that go along, and those that they look up. */
export function EntriesInUse({ project, filter, pinned, others, none }: Props) {
  const goAlong = pinned?.page.by_state.in_use ?? 0;
  const lookedUp = others.page.by_state.in_use;
  const used = others.page.pinned_characters;
  const most = project.pinned_size ?? 0;
  return (
    <>
      {goAlong === 0 && lookedUp === 0 && (
        <Section title="Entries" bare>
          <None>{none}</None>
        </Section>
      )}
      {pinned !== undefined && goAlong > 0 && (
        <Section
          title="Goes along with every task"
          mark={<Count of={goAlong} />}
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
          <EntryList label="Pinned entries" project={project} filter={filter} {...pinned} />
        </Section>
      )}
      {lookedUp > 0 && (
        <Section title="Looked up when needed" mark={<Count of={lookedUp} />}>
          <p className="hint onpage">
            The agents of every thread can look these up. They find them by their words, and by
            the line that says when an entry is needed.
          </p>
          <EntryList label="Entries" project={project} filter={filter} {...others} />
        </Section>
      )}
    </>
  );
}
