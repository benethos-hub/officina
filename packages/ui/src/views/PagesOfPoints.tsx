import { useState } from "react";

import type { Point, PointPage, Project } from "../api/types";
import { More } from "../blocks/Rows";
import { usePointPage } from "../live/memory";
import type { PointFilter } from "../live/memory";
import { MemoryEntry } from "./MemoryEntry";

interface Props {
  project: Project;
  filter: PointFilter;
  page: PointPage;
  /** Which points stand at another place of the page. They are not listed once more. */
  isElsewhere: (point: Point) => boolean;
}

/** The entries of one page, and below them the way to the page of older ones. */
export function PagesOfPoints({ page, ...rest }: Props) {
  const [further, setFurther] = useState(false);
  const last = page.points.at(-1);
  const isLast = !page.older || last === undefined;
  return (
    <>
      {page.points
        .filter((point) => !rest.isElsewhere(point))
        .map((point) => (
          <MemoryEntry
            key={point.id}
            entry={point}
            project={rest.project}
            pinned={page.pinned_characters}
          />
        ))}
      {!isLast && !further && (
        <More
          show={() => {
            setFurther(true);
          }}
        >
          Show older ones
        </More>
      )}
      {!isLast && further && <Older after={last.id} {...rest} />}
    </>
  );
}

/** The page behind a point. It loads when a person asks for it. */
function Older({ after, ...rest }: Omit<Props, "page"> & { after: number }) {
  const { data: page } = usePointPage(rest.project.id, rest.filter, after);
  if (page === null) return null;
  return <PagesOfPoints page={page} {...rest} />;
}
