import { usePoint } from "../live/points";
import { showHidden } from "./hidden";
import type { Known } from "./ofPoints";

interface Props {
  number: number;
  known: Known;
}

/** The words of a point that another one names. */
export function TextOfPoint({ number, known }: Props) {
  const point = known.points.get(number);
  return point === undefined ? <FromElsewhere number={number} /> : showHidden(point.text);
}

/** A point that is not of this run lies in the thread or in the project. */
function FromElsewhere({ number }: { number: number }) {
  const { data: point } = usePoint(number);
  return point === null ? `point ${String(number)}` : showHidden(point.text);
}
