// The cards of what waits in the runs that a page follows through their fields of
// progress.

import { Fragment } from "react";

import type { Agent, RunOfThread, WaitingForPerson } from "../api/types";
import type { Step } from "../blocks/PageHead";
import { useMay } from "./access";
import { runAddress } from "./address";
import { nameAgents } from "./AgentTree";
import { isPausedForPerson } from "./atWork";
import { Commands, keyOf } from "./Commands";
import { Question } from "./Question";
import { WaitingPause } from "./WaitingPause";
import { isForPerson } from "./whyPaused";

interface Props {
  /** The agents of the runs that the page follows. */
  followed: ReadonlyMap<string, Agent[]>;
  runs: RunOfThread[];
  projectId: string;
  /** The list of what waits, where the server gave it. It says since when. */
  asked?: WaitingForPerson[] | undefined;
}

/**
 * The commands come from here for everybody. A question and a pause come from here for one
 * who only reads, since the lists of what waits are for those who may act.
 */
export function FollowedCards({ followed, runs, projectId, asked = [] }: Props) {
  const mayAct = useMay("operate");
  return [...followed].map(([runId, agents]) => {
    const names = nameAgents(agents);
    const place = runs.find((run) => run.id === runId)?.place;
    const way =
      place === undefined
        ? undefined
        : [{ label: `Run ${String(place)}`, address: runAddress(runId) }];
    return agents.map((agent) => {
      const name = names.get(agent.id) ?? "";
      return (
        <Fragment key={agent.id}>
          <Commands
            agent={agent}
            name={name}
            way={way}
            sinceOf={(command) =>
              asked.find(
                (one) =>
                  one.agent_id === agent.id &&
                  one.command !== null &&
                  keyOf(one.command) === keyOf(command),
              )?.since
            }
          />
          {!mayAct && (
            <ForReader agent={agent} name={name} projectId={projectId} way={way} />
          )}
        </Fragment>
      );
    });
  });
}

interface ForReaderProps {
  agent: Agent;
  name: string;
  projectId: string;
  way: Step[] | undefined;
}

/** The question of an agent and its pause, without a way to act on them. */
function ForReader({ agent, name, projectId, way }: ForReaderProps) {
  const { question, pause_reason: reason, paused_since: since } = agent;
  return (
    <>
      {agent.parent_id === null && question !== null && (
        <Question
          key={question}
          agentId={agent.id}
          name={name}
          question={question}
          projectId={projectId}
          way={way}
        />
      )}
      {isPausedForPerson(agent) && isForPerson(reason) && since !== null && (
        <WaitingPause
          pause={{ agent_id: agent.id, agent: name, pause_reason: reason, since }}
          way={way}
        />
      )}
    </>
  );
}
