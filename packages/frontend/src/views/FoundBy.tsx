import type { Point } from "../api/types";
import { Fact } from "../blocks/Card";
import { Link } from "../blocks/Link";
import { pointAddress, runAddress, threadAddress } from "./address";
import { showHidden } from "./hidden";
import "./memory.css";

interface Props {
  name: string;
  who: NonNullable<Point["found_by"]>;
  /** The number of the point in the run. The run leads there. */
  original: number | null;
  /** A clearing of the archive removed the original. */
  removed?: boolean;
  /** Name the thread too, where the page does not say it already. */
  withThread?: boolean;
}

/** The agent that found a point, with a way to its run. */
export function FoundBy(props: Props) {
  const { name, who, original, removed = false, withThread = false } = props;
  const { type, run_id: run, place, thread_id: threadId, thread } = who;
  return (
    <Fact name={name}>
      {type},{" "}
      <Link href={original === null ? runAddress(run) : pointAddress(run, original)}>
        run {place}
      </Link>
      {withThread && threadId !== null && (
        <>
          {" "}
          of <Link href={threadAddress(threadId)}>{showHidden(thread ?? "")}</Link>
        </>
      )}
      {original === null && removed && (
        <small className="aside"> (its original was removed from the archive)</small>
      )}
    </Fact>
  );
}
