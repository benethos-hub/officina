import { useState } from "react";

import { RefusedError, post } from "../api/post";
import type { PausedForPerson } from "../api/types";
import { Ask } from "../blocks/Ask";
import { Button, Buttons } from "../blocks/Button";
import type { Step } from "../blocks/PageHead";
import { useMay } from "./access";
import { useSending } from "./sending";
import { Time } from "./Time";
import { isForPerson, sayWhatHelps, sayWhy } from "./whyPaused";
import type { ForPerson } from "./whyPaused";

interface EntryProps {
  pause: Pick<PausedForPerson, "agent_id" | "agent" | "pause_reason" | "since">;
  way?: Step[] | undefined;
}

/** An agent that stands still until a person puts something in order and lets it go on. */
export function WaitingPause({ pause, way }: EntryProps) {
  // The entry goes away when the server says that the agent goes on.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");
  const { agent_id: id, agent, pause_reason: reason } = pause;
  if (!isForPerson(reason)) return null;

  function goOn() {
    void send(async () => {
      try {
        await post(`/api/agents/${encodeURIComponent(id)}/go-on`);
      } catch (error) {
        // Another person was faster.
        if (!(error instanceof RefusedError) || error.status !== 409) throw error;
      }
      setSent(true);
    });
  }

  return (
    <Ask
      label={`The pause of ${agent}`}
      way={way}
      since={
        <>
          {agent} is paused since <Time value={pause.since} />
        </>
      }
    >
      <h3>{sayWhy(reason)}</h3>
      <p>{sayWhatHelps(reason)}</p>
      {mayAct && (
        <Buttons>
          <Button disabled={sending || sent} onClick={goOn}>
            Let it go on
          </Button>
        </Buttons>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </Ask>
  );
}

/** For each reason that several agents have, one button that lets all of them go on. */
export function EveryPause({ pauses }: { pauses: PausedForPerson[] }) {
  const reasons = [...new Set(pauses.map((one) => one.pause_reason))].filter(isForPerson);
  return reasons.map((reason) => {
    const count = pauses.filter((one) => one.pause_reason === reason).length;
    return count > 1 && <AllOf key={reason} reason={reason} count={count} />;
  });
}

function AllOf({ reason, count }: { reason: ForPerson; count: number }) {
  const { sending, failed, send } = useSending();
  const mayAct = useMay("operate");

  function letAllGoOn() {
    void send(async () => {
      await post("/api/agents/go-on", { reason });
    });
  }

  return (
    <div className="note">
      <p>
        {sayWhy(reason)} {count} agents are paused.
      </p>
      {mayAct && (
        <Button small disabled={sending} onClick={letAllGoOn}>
          Let all {count} go on
        </Button>
      )}
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}
