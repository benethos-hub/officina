import type { Point } from "../api/types";
import { Fact } from "../blocks/Card";
import { Chip } from "../blocks/Chip";
import { AboutPoint } from "./AboutPoint";
import { FoundBy } from "./FoundBy";
import { showHidden } from "./hidden";
import { ListOfPoints } from "./ListOfPoints";
import { fateOf, knownOf } from "./ofPoints";

const HINT = "What the agents marked, so that the next one does not have to find it again.";
/** How many stand there at first. Below them the page lists the runs. */
const NEWEST = 5;

interface Props {
  /** The points of the thread, the oldest first. */
  points: Point[];
  /** The thread takes more tasks. */
  open: boolean;
  /** The point that a link led to. */
  led: number | undefined;
}

/** What the runs of a thread left for the next one. The newest stands first. */
export function PointsOfThread({ points, open, led }: Props) {
  const known = knownOf(points, []);
  const newest = points.toReversed();
  const rest = {
    known,
    led,
    most: NEWEST,
    from: sayWho,
    mark: (point: Point) => {
      const fate = fateOf(point, known);
      return fate === null ? undefined : <Chip look="idle">{fate}</Chip>;
    },
  };
  return (
    <>
      <ListOfPoints
        {...rest}
        title="Points for later"
        hint={open ? `${HINT} The next run of this thread can read them.` : HINT}
        points={newest.filter((point) => point.kind !== "finding")}
      >
        {(point) => (
          <AboutPoint point={point} known={known}>
            {point.found_by !== null && (
              <FoundBy name="Marked by" who={point.found_by} original={point.made_from} />
            )}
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
              <FoundBy name="Found by" who={point.found_by} original={point.made_from} />
            )}
            {point.outcome === "dropped" && point.outcome_reason !== "" && (
              <Fact name="Why it was dropped">{showHidden(point.outcome_reason)}</Fact>
            )}
            {point.outcome === "open" && point.state === "in_use" && (
              <Fact name="What became of it">Nobody has dealt with it yet.</Fact>
            )}
          </AboutPoint>
        )}
      </ListOfPoints>
    </>
  );
}

function sayWho({ found_by: who }: Point): string | undefined {
  if (who === null) return undefined;
  return who.place === null ? who.type : `${who.type}, run ${String(who.place)}`;
}
