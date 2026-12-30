import type { Point } from "../api/types";
import { Fact } from "../blocks/Card";
import { Link } from "../blocks/Link";
import { pointAddress, runAddress, threadAddress } from "./address";
import { showHidden } from "./hidden";

interface Props {
  name: string;
  who: NonNullable<Point["found_by"]>;
  /** The number of the point in the run. The run leads there. */
  original: number | null;
  /** Name the thread too, where the page does not say it already. */
  withThread?: boolean;
}

/** The agent that found a point, with a way to its run. */
export function FoundBy({ name, who, original, withThread = false }: Props) {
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
    </Fact>
  );
}
