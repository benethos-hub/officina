import type { Point, Project } from "../api/types";
import { Fact } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { Link } from "../blocks/Link";
import { AboutPoint } from "./AboutPoint";
import { entriesFrom, memoryAddress } from "./address";
import { DoneByProject } from "./DoneByProject";
import { EntryChip } from "./EntryChip";
import { FoundBy } from "./FoundBy";
import { showHidden } from "./hidden";
import { ListOfPoints } from "./ListOfPoints";
import { fateOf, knownOf } from "./ofPoints";

const HINT = "What the agents marked, so that the next one does not have to find it again.";
/** How many stand there at first. Below them the page lists the runs. */
const NEWEST = 5;

interface Props {
  threadId: string;
  project: Project;
  /** The points of the thread, the oldest first. */
  points: Point[];
  /**
   * What the project made from them, the newest first. Null at a server that is older than
   * the memory of a project.
   */
  entries: Point[] | null;
  /** The thread takes more tasks. */
  open: boolean;
  /** The point that a link led to. */
  led: number | undefined;
}

/** What the runs of a thread left for the next one. The newest stands first. */
export function PointsOfThread({ threadId, project, points, entries, open, led }: Props) {
  const known = knownOf(points, []);
  const newest = points.toReversed();
  // Of several that were made from one point the newest counts.
  const entryOf = ({ id }: Point) => entries?.find((one) => one.made_from === id);
  const done = (point: Point) => {
    const entry = entryOf(point);
    return (
      entry !== undefined && <DoneByProject point={point} entry={entry} project={project} />
    );
  };
  const rest = {
    known,
    led,
    most: NEWEST,
    from: sayWho,
    mark: (point: Point) => {
      const fate = fateOf(point, known);
      if (fate !== null) return <Chip look="idle">{fate}</Chip>;
      const entry = entryOf(point);
      if (entry === undefined) return undefined;
      return <EntryChip entry={entry} project={project} inUse="in the memory" />;
    },
  };
  return (
    <>
      <ListOfPoints
        {...rest}
        title="Points for later"
        hint={
          <>
            {HINT}
            {open && " The next run of this thread can read them."}
            {entries !== null && (
              <>
                {" "}
                What holds for the whole project goes into its{" "}
                <Link
                  href={
                    entries.length === 0
                      ? memoryAddress(project.id)
                      : entriesFrom(project.id, threadId)
                  }
                >
                  memory
                </Link>
                .
              </>
            )}
          </>
        }
        points={newest.filter((point) => point.kind !== "finding")}
      >
        {(point) => (
          <AboutPoint point={point} known={known}>
            {point.found_by !== null && (
              <FoundBy name="Marked by" who={point.found_by} {...originalOf(point)} />
            )}
            {done(point)}
          </AboutPoint>
        )}
      </ListOfPoints>
      <ListOfPoints
        {...rest}
        title="What the checks found"
        points={newest.filter((point) => point.kind === "finding")}
      >
        {(point) => (
          <AboutPoint point={point} known={known}>
            {point.found_by !== null && (
              <FoundBy name="Found by" who={point.found_by} {...originalOf(point)} />
            )}
            {point.outcome === "dropped" && point.outcome_reason !== "" && (
              <Fact name="Why it was dropped">{showHidden(point.outcome_reason)}</Fact>
            )}
            {point.outcome === "open" && point.state === "in_use" && (
              <Fact name="What became of it">Nobody has dealt with it yet.</Fact>
            )}
            {done(point)}
          </AboutPoint>
        )}
      </ListOfPoints>
    </>
  );
}

/** What the thread got it from: a point of the first agent of a run. */
function originalOf({ made_from: original, original_removed: removed }: Point) {
  return { original: removed ? null : original, removed };
}

function sayWho({ found_by: who }: Point): string | undefined {
  if (who === null) return undefined;
  return who.place === null ? who.type : `${who.type}, run ${String(who.place)}`;
}
