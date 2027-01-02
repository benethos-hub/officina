// The agents of the runs that a page follows through their fields of progress. So the page
// can show what waits there without a connection of its own.

import { useCallback, useState } from "react";

import type { Agent } from "../api/types";

/** Tell the page the agents of a run that a field of progress follows. */
export type ReportAgents = (runId: string, agents: Agent[]) => void;

export function useFollowedRuns(): [ReadonlyMap<string, Agent[]>, ReportAgents] {
  const [followed, setFollowed] = useState<ReadonlyMap<string, Agent[]>>(new Map());
  const report = useCallback<ReportAgents>((runId, agents) => {
    setFollowed((before) => new Map(before).set(runId, agents));
  }, []);
  return [followed, report];
}
