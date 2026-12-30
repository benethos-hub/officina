import { useState } from "react";

import type { Agent } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Area, Form } from "../blocks/Form";
import { MAX_KEEP, askToCompact, takeWishBack } from "../live/compaction";
import { hasEnded } from "./atWork";
import { showHidden } from "./hidden";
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
}

/**
 * The way to ask an agent to compact its history, with a few words on what to keep. A wish
 * that waits stands here until the mark is there, and can be taken back.
 */
export function AskToCompact({ agent, name, under }: Props) {
  const [asking, setAsking] = useState(false);
  const [words, setWords] = useState("");
  const { sending, failed, send } = useSending();
  const wish = agent.compaction_wish ?? null;
  // A server of an earlier version compacts nothing.
  if (agent.compaction_wish === undefined || hasEnded(agent)) return null;
  const waits = agent.state === "waiting";

  if (wish !== null) {
    return (
      <div className="asked-for" role="status">
        <p className="hint">
          You asked for a compaction, <Time value={wish.time} />. {sayWhen(under, waits)}
        </p>
        {wish.keep !== null && <p className="quoted">{showHidden(wish.keep)}</p>}
        {!under && (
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
          }}
        >
          Compact now
        </Button>
      </div>
    );
  }
  return (
    <Form
      label={`Compact the history of ${name}`}
      send={() => {
        void send(async () => {
          await askToCompact(agent.id, words);
          setAsking(false);
          setWords("");
        });
      }}
    >
      <Area
        label="What to keep"
        hint="A few words for the summary. You can leave it empty."
        value={words}
        change={setWords}
        rows={3}
        maxLength={MAX_KEEP}
      />
      <Buttons>
        <Button look="main" small type="submit" disabled={sending}>
          Compact
        </Button>
        <Button
          small
          onClick={() => {
            setAsking(false);
          }}
        >
          Cancel
        </Button>
      </Buttons>
      <p className="hint">
        {waits
          ? "The agent waits for others. It is not woken, and compacts when it goes on."
          : "It happens before the next request to the model."}{" "}
        This page keeps everything that stands on it.
      </p>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}

function sayWhen(under: boolean, waits: boolean): string {
  if (under) return "The agent is at it.";
  return waits
    ? "It happens when the agent goes on."
    : "It happens before the next request to the model.";
}
