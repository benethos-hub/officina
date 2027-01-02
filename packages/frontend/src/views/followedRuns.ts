// The agents of the runs that a page follows through their fields of progress. So the page
// can show what waits there without a connection of its own.

import { useCallback, useState } from "react";

import type { Agent, WaitingForPerson } from "../api/types";
import { asksAPerson, isPausedForPerson } from "./atWork";

/** Tell the page the agents of a run that a field of progress follows. */
export type ReportAgents = (runId: string, agents: Agent[]) => void;

type Followed = ReadonlyMap<string, Agent[]>;

export function useFollowedRuns(): [Followed, ReportAgents] {
  const [followed, setFollowed] = useState<Followed>(new Map());
  const report = useCallback<ReportAgents>((runId, agents) => {
    setFollowed((before) => new Map(before).set(runId, agents));
  }, []);
  return [followed, report];
}

/** The runs in which something waits for an answer or a verdict, as far as the page knows. */
export function askingRuns(asked: WaitingForPerson[], followed: Followed): Set<string> {
  const followedAsking = [...followed].filter(([, agents]) => agents.some(asksAPerson));
  return new Set([...asked.map((one) => one.run_id), ...followedAsking.map(([id]) => id)]);
}

/** Whether the followed agents have a card for the one who reads the page. */
export function hasCards(followed: Followed, mayAct: boolean): boolean {
  return [...followed.values()].flat().some(
    (agent) =>
      agent.commands.length > 0 ||
      (!mayAct && (asksAPerson(agent) || isPausedForPerson(agent))),
  );
}

/** Whether one of the followed agents is paused until a person acts. */
export function hasPaused(followed: Followed): boolean {
  return [...followed.values()].flat().some(isPausedForPerson);
}
