import type { Point, PointPage, Project } from "../api/types";
import { LongList } from "../blocks/LongList";
import type { SoFar } from "../blocks/LongList";
import { Unfolds } from "../blocks/Unfold";
import { isSearch } from "../live/memory";
import type { PointFilter } from "../live/memory";
import { MemoryEntry } from "./MemoryEntry";

interface Props {
  /** What the list holds, for a screen reader. */
  label: string;
  project: Project;
  filter: PointFilter;
  soFar: SoFar;
  /** What the server gave for this list. */
  page: PointPage;
  /** Those of the page that stand in the list. */
  entries?: Point[];
}

/** Entries of the memory, each of which opens in its row. */
export function EntryList({ label, project, filter, soFar, page, entries }: Props) {
  const { points, by_state: counts, pinned_characters: pinned } = page;
  const shown = entries ?? points;
  // The others stand at another place of the page.
  const others = points.length - shown.length;
  return (
    <LongList soFar={soFar} shown={shown.length} of={counts[filter.state] - others}>
      <Unfolds label={label} whole={isSearch(filter)}>
        {shown.map((point) => (
          <MemoryEntry key={point.id} entry={point} project={project} pinned={pinned} />
        ))}
      </Unfolds>
    </LongList>
  );
}
