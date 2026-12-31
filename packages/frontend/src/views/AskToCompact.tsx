import { useState } from "react";

import type { Agent } from "../api/types";
import { Button } from "../blocks/Button";
import { askToCompact, takeWishBack } from "../live/compaction";
import { hasEnded } from "./atWork";
import { showHidden } from "./hidden";
import { KeepForm } from "./KeepForm";
import { usePersons } from "./persons";
import { useSending } from "./sending";
import { Time } from "./Time";
import "./compact.css";
import "./turn.css";

interface Props {
  agent: Agent;
  /** The name of the agent in its run. */
  name: string;
  /** Its history is compacted in this moment. */
  under: boolean;
  /** A person can say what to keep. */
  takesWords?: boolean;
  /** Called when a person begins to ask. No other agent takes the place of this one then. */
  stay: () => void;
}

/**
 * The way to ask an agent to compact its history, with a few words on what to keep. A wish
 * that waits stands here until the mark is there. It can be taken back until the agent
 * begins with it.
 */
export function AskToCompact({ agent, name, under, takesWords = true, stay }: Props) {
  const { first, isOther } = usePersons();
  const [asking, setAsking] = useState(false);
  const { sending, failed, send } = useSending();
  const wish = agent.compaction_wish ?? null;
  // A server of an earlier version compacts nothing.
  if (agent.compaction_wish === undefined || hasEnded(agent)) return null;
  const waits = agent.state === "waiting";

  if (wish !== null) {
    // The server takes no wish back that its agent has begun with.
    const atIt = under || wish.begun;
    return (
      <div className="asked-for" role="status">
        <p className="hint">
          {isOther(wish.by_user) ? first(wish.by_user) : "You"} asked for a compaction, <Time value={wish.time} />. {sayWhen(atIt, waits)}
        </p>
        {wish.keep !== null && <p className="quoted">{showHidden(wish.keep)}</p>}
        {!atIt && (
          <Button
            small
            disabled={sending}
            onClick={() => {
              void send(async () => {
                await takeWishBack(agent.id);
              });
            }}
          >
            Take it back
          </Button>
        )}
        {failed !== null && <p role="alert">{failed}</p>}
      </div>
    );
  }
  if (under) return null;
  if (!asking) {
    return (
      <div className="asked-for">
        <Button
          small
          aria-label={`Compact the history of ${name} now`}
          onClick={() => {
            setAsking(true);
            stay();
          }}
        >
          Compact now
        </Button>
      </div>
    );
  }
  return (
    <KeepForm
      takesWords={takesWords}
      label={`Compact the history of ${name}`}
      when={
        waits
          ? "The agent waits for others. It is not woken, and compacts when it goes on."
          : "It happens before the next request to the model."
      }
      ask={(keep) => askToCompact(agent.id, keep)}
      done={() => {
        setAsking(false);
      }}
    />
  );
}

function sayWhen(atIt: boolean, waits: boolean): string {
  if (atIt) return "The agent is at it.";
  return waits
    ? "It happens when the agent goes on."
    : "It happens before the next request to the model.";
}
