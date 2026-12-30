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
  /** Entries that the page shows below this. They are not named here as well. */
  below?: Point[];
  /** What only this page says of it. */
  children?: ReactNode;
  /** How it came to be what it is, on a page with room for it. */
  story?: ReactNode;
}

/** What there is to know about a point beside its words. */
export function AboutPoint({ point, known, below = [], children, story }: Props) {
  const isBelow = (number: number) => below.some((one) => one.id === number);
  const { replaced_by: newer } = point;
  const olderOnes = olderThan(point).filter(([, number]) => !isBelow(number));
  return (
    <Facts>
      {point.reason !== "" && <Fact name="Why">{showHidden(point.reason)}</Fact>}
      {point.evidence.length > 0 && (
        <Fact name="Rests on">
          <RestsOn evidence={point.evidence} />
        </Fact>
      )}
      {children}
      {olderOnes.map(([name, number]) => (
        <Fact key={number} name={name}>
          <TextOfPoint number={number} known={known} />
        </Fact>
      ))}
      {newer !== null && !isBelow(newer) && (
        <Fact name={sayNewer(point, known)}>
          <TextOfPoint number={newer} known={known} />
        </Fact>
      )}
      {/* An agent names a point by its number, as in an answer. */}
      <Fact name="Number">{point.id}</Fact>
      {Boolean(story) && <Fact name="How it got here">{story}</Fact>}
    </Facts>
  );
}

/**
 * The points that one puts right, or whose place it took. The one that its agent named is
 * of a level above, or an entry of the project. That one can have kept its place.
 */
function olderThan(point: Point): [name: string, number: number][] {
  const { level, corrects, took_place_of: took = [] } = point;
  const name = level === "project" ? "Took the place of" : "Puts right";
  const lost = took.map((one): [string, number] => [name, one]);
  if (corrects === null || took.includes(corrects)) return lost;
  return [["Puts right", corrects], ...lost];
}

function sayNewer(point: Point, { points }: Known): string {
  if (point.level === "project") return "In its place";
  const later = points.get(point.replaced_by ?? 0)?.found_by?.place ?? null;
  if (later === null || later === point.found_by?.place) return "Put right by";
  return `Put right in run ${String(later)}`;
}
