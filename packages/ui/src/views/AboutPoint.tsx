import type { ReactNode } from "react";

import type { Point } from "../api/types";
import { Fact, Facts } from "../blocks/Card";
import { showHidden } from "./hidden";
import type { Known } from "./ofPoints";
import { RestsOn } from "./RestsOn";
import { TextOfPoint } from "./TextOfPoint";

interface Props {
  point: Point;
  known: Known;
  /** What only this page says of it. */
  children?: ReactNode;
  /** How it came to be what it is, on a page with room for it. */
  story?: ReactNode;
}

/** What there is to know about a point beside its words. */
export function AboutPoint({ point, known, children, story }: Props) {
  return (
    <Facts>
      {point.reason !== "" && <Fact name="Why">{showHidden(point.reason)}</Fact>}
      {point.evidence.length > 0 && (
        <Fact name="Rests on">
          <RestsOn evidence={point.evidence} />
        </Fact>
      )}
      {children}
      {putRightBy(point, known).map((number) => (
        <Fact key={number} name="Puts right">
          <TextOfPoint number={number} known={known} />
        </Fact>
      ))}
      {point.replaced_by !== null && (
        <Fact name={sayPutRight(point, known)}>
          <TextOfPoint number={point.replaced_by} known={known} />
        </Fact>
      )}
      {/* An agent names a point by its number, as in an answer. */}
      <Fact name="Number">{point.id}</Fact>
      {Boolean(story) && <Fact name="How it got here">{story}</Fact>}
    </Facts>
  );
}

/**
 * The points that one puts right. It names a point of a level above. Of its own level
 * the others name the one that took their place.
 */
function putRightBy({ id, corrects }: Point, { points }: Known): number[] {
  const others = [...points.values()].filter((one) => one.replaced_by === id);
  return [...(corrects === null ? [] : [corrects]), ...others.map((one) => one.id)];
}

function sayPutRight(point: Point, { points }: Known): string {
  const later = points.get(point.replaced_by ?? 0)?.found_by?.place ?? null;
  if (later === null || later === point.found_by?.place) return "Put right by";
  return `Put right in run ${String(later)}`;
}
