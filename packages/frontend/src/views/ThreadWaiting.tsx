import type { Agent, RunOfThread } from "../api/types";
import { Pinned } from "../blocks/History";
import type { Waiting } from "../live/waiting";
import { useMay } from "./access";
import { FollowedCards } from "./FollowedCards";
import { hasCards } from "./followedRuns";
import { nameOf, WaitingEntry } from "./WaitingEntry";

interface Props {
  /** What waits for the one who reads the page, without the commands. */
  listed: Waiting[];
  /** The agents of the runs that the page follows. */
  followed: ReadonlyMap<string, Agent[]>;
  runs: RunOfThread[];
  projectId: string;
}

/**
 * What waits in a thread, above its field. Everybody who reads the thread sees it, and
 * whoever may act on it gets the act.
 */
export function ThreadWaiting({ listed, followed, runs, projectId }: Props) {
  const mayAct = useMay("operate");
  const mayDecide = useMay("own");
  const own = mayAct && listed.length > 0;
  if (!own && !hasCards(followed, mayAct)) return null;
  return (
    <Pinned label={own || mayDecide ? "Waiting for you" : "Waiting"}>
      {mayAct && listed.map((one) => <WaitingEntry key={nameOf(one)} one={one} from="thread" />)}
      <FollowedCards followed={followed} runs={runs} projectId={projectId} />
    </Pinned>
  );
}
