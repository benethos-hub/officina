import type { Point } from "../api/types";
import { Fold } from "../blocks/Fold";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { Origin } from "./Origin";
import { RestsOn } from "./RestsOn";
import { sayWhenNeeded } from "./WhenNeeded";

interface Props {
  point: Point;
  /** For a low place. Why it matters and what it rests on are folded. */
  short: boolean;
}

/** A point in a card on which a person decides something. */
export function PointInCard({ point, short }: Props) {
  const needed = sayWhenNeeded(point.line);
  const why = (
    <>
      {point.reason !== "" && <p className="because">{showHidden(point.reason)}</p>}
      {point.evidence.length > 0 && (
        <p className="hint">
          It rests on <RestsOn evidence={point.evidence} />.
        </p>
      )}
      <p className="hint">
        <Origin point={point} />
      </p>
      {point.pinned && <p className="hint">It is pinned and goes along with every task.</p>}
    </>
  );
  return (
    <div className="pointincard">
      <p className="point">
        <KindOf kind={point.kind} />
        {showHidden(point.text)}
      </p>
      {needed !== undefined && <p className="hint">{needed}</p>}
      {short ? <Fold summary="Why, and what it rests on">{why}</Fold> : why}
    </div>
  );
}
