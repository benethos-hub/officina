import type { ReactNode } from "react";

import type { Point } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";
import { Unfold, Unfolds } from "../blocks/Unfold";
import { showHidden } from "./hidden";
import { KindOf } from "./kinds";
import "./memory.css";
import { fateOf, newestOf } from "./ofPoints";
import type { Known } from "./ofPoints";
import { shortOf } from "./short";
import "./turn.css";

interface Props {
  title: string;
  hint?: string;
  points: Point[];
  known: Known;
  /** The point that a link led to. */
  led?: number | undefined;
  /** Who found it, where the page does not say that already. */
  from?: (point: Point) => string | undefined;
  /** What became of a point that is no finding. */
  mark: (point: Point) => ReactNode;
  /** What stands below a point once it is open. */
  children: (point: Point) => ReactNode;
}

/** Points below a heading, each as a row that opens. Without a point it shows nothing. */
export function ListOfPoints(props: Props) {
  const { title, hint = "", points, known, led, from, mark, children } = props;
  if (points.length === 0) return null;
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      {hint !== "" && <p className="hint">{hint}</p>}
      <Unfolds label={title} tight>
        {points.map((point) => (
          <Unfold
            key={point.id}
            name={<KindOf kind={point.kind} />}
            text={showHidden(lineOf(point))}
            about={from?.(point)}
            mark={
              point.kind === "finding" ? (
                <OutcomeChip finding={point} known={known} />
              ) : (
                mark(point)
              )
            }
            led={point.id === led}
          >
            {lineOf(point) !== point.text && (
              <p className="quoted">{showHidden(point.text)}</p>
            )}
            {children(point)}
          </Unfold>
        ))}
      </Unfolds>
    </section>
  );
}

/** What stands in the row of a point. A note can be long. */
function lineOf({ kind, text }: Point): string {
  return kind === "note" ? shortOf(text) : text;
}

const OUTCOMES: Record<NonNullable<Point["outcome"]>, [Look, string]> = {
  open: ["wait", "open"],
  settled: ["ok", "settled"],
  dropped: ["idle", "dropped"],
};

/** What became of a finding. */
function OutcomeChip({ finding, known }: { finding: Point; known: Known }) {
  const newest = newestOf(finding, known);
  const fate = fateOf(newest, known);
  // An open one can lie where nobody reads it any more.
  if (newest.outcome === "open" && (newest.state !== "in_use" || fate === "left")) {
    return <Chip look="idle">{fate}</Chip>;
  }
  const [look, words] = OUTCOMES[newest.outcome ?? "open"];
  return <Chip look={look}>{words}</Chip>;
}
