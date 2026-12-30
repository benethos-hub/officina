import { useState } from "react";
import type { ReactNode } from "react";

import type { Point } from "../api/types";
import { Button } from "../blocks/Button";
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
  hint?: ReactNode;
  /** The newest first, when there is a `most`. */
  points: Point[];
  /** How many stand there at first. A button shows the older ones. */
  most?: number;
  known: Known;
  /** The point that a link led to. */
  led: number | undefined;
  /** Who found it, where the page does not say that already. */
  from?: (point: Point) => string | undefined;
  /** What became of a point that is no finding. */
  mark: (point: Point) => ReactNode;
  /** What stands below a point once it is open. */
  children: (point: Point) => ReactNode;
}

/** Points below a heading, each as a row that opens. Without a point it shows nothing. */
export function ListOfPoints(props: Props) {
  const { title, hint, points, most = Infinity, known, led, from, mark, children } = props;
  const older = useOlder(points, most);
  const [all, setAll] = useState(false);
  const isLed = older.some((point) => point.id === led);
  const shown = all || isLed ? points : points.slice(0, points.length - older.length);
  if (points.length === 0) return null;
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      {Boolean(hint) && <p className="hint">{hint}</p>}
      <Unfolds label={title} tight>
        {shown.map((point) => (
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
      {older.length > 0 && !isLed && (
        <Button
          small
          onClick={() => {
            setAll(!all);
          }}
        >
          {all ? "Show fewer" : sayOlder(older, known)}
        </Button>
      )}
    </section>
  );
}

/**
 * The points that a list leaves out at first. New ones come on top of the others. None of
 * those goes away for them, since a person may be reading it.
 */
function useOlder(points: Point[], most: number): Point[] {
  // A single older one takes no more room than the button.
  const [last] = useState(() => (points.length > most + 1 ? points[most - 1] : undefined));
  const place = points.findIndex((point) => point.id === last?.id);
  return place === -1 ? [] : points.slice(place + 1);
}

function sayOlder(older: Point[], known: Known): string {
  const open = older.filter((point) => isOpen(newestOf(point, known), known)).length;
  const button = `Show ${String(older.length)} older ones`;
  return open === 0 ? button : `${button}, ${String(open)} open`;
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
  if (newest.outcome === "open" && !isOpen(newest, known)) {
    return <Chip look="idle">{fateOf(newest, known)}</Chip>;
  }
  const [look, words] = OUTCOMES[newest.outcome ?? "open"];
  return <Chip look={look}>{words}</Chip>;
}

/** Say whether a finding is open, and lies where someone still reads it. */
function isOpen(newest: Point, known: Known): boolean {
  const { outcome, state } = newest;
  return outcome === "open" && state === "in_use" && fateOf(newest, known) !== "left";
}
