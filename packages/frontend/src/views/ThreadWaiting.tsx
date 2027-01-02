import type { Agent, RunOfThread } from "../api/types";
import { Pinned } from "../blocks/History";
import type { Waiting } from "../live/waiting";
import { useMay } from "./access";
import { runAddress } from "./address";
import { nameAgents } from "./AgentTree";
import { Commands } from "./Commands";
import { nameOf, WaitingEntry } from "./WaitingEntry";

interface Props {
  /** What waits for the one who reads the page, without the commands. */
  listed: Waiting[];
  /** The agents of the runs that the page follows. */
  followed: ReadonlyMap<string, Agent[]>;
  runs: RunOfThread[];
}

/**
 * What waits in a thread, above its field. The commands come from the run that works there,
 * as on the page of a run. So everybody who reads the thread sees them.
 */
export function ThreadWaiting({ listed, followed, runs }: Props) {
  const mayAct = useMay("operate");
  const mayDecide = useMay("own");
  const asking = [...followed].filter(([, agents]) =>
    agents.some((agent) => agent.commands.length > 0),
  );
  const own = mayAct && listed.length > 0;
  if (!own && asking.length === 0) return null;
  return (
    <Pinned label={own || mayDecide ? "Waiting for you" : "Waiting"}>
      {mayAct && listed.map((one) => <WaitingEntry key={nameOf(one)} one={one} from="thread" />)}
      {asking.map(([runId, agents]) => {
        const names = nameAgents(agents);
        const place = runs.find((run) => run.id === runId)?.place;
        const way =
          place === undefined
            ? undefined
            : [{ label: `Run ${String(place)}`, address: runAddress(runId) }];
        return agents.map((agent) => (
          <Commands key={agent.id} agent={agent} name={names.get(agent.id) ?? ""} way={way} />
        ));
      })}
    </Pinned>
  );
}
