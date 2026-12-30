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
}

/** What there is to know about a point beside its words. */
export function AboutPoint({ point, known, children }: Props) {
  return (
    <Facts>
      {point.reason !== "" && <Fact name="Why">{showHidden(point.reason)}</Fact>}
      {point.evidence.length > 0 && (
        <Fact name="Rests on">
          <RestsOn evidence={point.evidence} />
        </Fact>
      )}
      {children}
      {point.corrects !== null && (
        <Fact name="Puts right">
          <TextOfPoint number={point.corrects} known={known} />
        </Fact>
      )}
      {point.replaced_by !== null && (
        <Fact name="Put right by">
          <TextOfPoint number={point.replaced_by} known={known} />
        </Fact>
      )}
      {/* An agent names a point by its number, as in an answer. */}
      <Fact name="Number">{point.id}</Fact>
    </Facts>
  );
}
