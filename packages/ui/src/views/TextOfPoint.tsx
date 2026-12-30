import { usePoint } from "../live/points";
import { showHidden } from "./hidden";
import { LinkToPoint } from "./LinkToPoint";
import "./memory.css";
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

/** A point of another page: one of the thread, or an entry of the project. */
function FromElsewhere({ number }: { number: number }) {
  const { data: point, unknown } = usePoint(number);
  if (point === null) {
    return (
      <>
        point {number}
        {unknown && <small className="aside"> (removed from the archive)</small>}
      </>
    );
  }
  return (
    <>
      {showHidden(point.text)}{" "}
      <small className="aside">
        (<LinkToPoint point={point} />)
      </small>
    </>
  );
}
