import type { PointPage, Thread } from "../api/types";
import { Link } from "../blocks/Link";
import { entriesFrom } from "./address";

interface Props {
  thread: Pick<Thread, "id" | "project_id">;
  /** What the project made from the points of the thread. */
  entries: PointPage | null;
}

/**
 * How many entries of the memory came from a thread and stay there when it is closed
 * without its result. Some of them can speak of work that is no part of the project then.
 */
export function StillInUse({ thread, entries }: Props) {
  const count = entries?.by_state.in_use ?? 0;
  if (count === 0) return null;
  const isOne = count === 1;
  return (
    <>
      {isOne ? "1 entry" : `${String(count)} entries`} of the memory came from this thread.{" "}
      {isOne ? "It stays" : "They stay"} in use.{" "}
      <Link href={entriesFrom(thread.project_id, thread.id)}>
        {isOne ? "See it" : "See them"}
      </Link>
    </>
  );
}
