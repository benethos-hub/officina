import { useState } from "react";

import { RefusedError, post } from "../api/post";
import type { Agent } from "../api/types";
import { Button } from "../blocks/Button";
import { useMay } from "./access";
import { useSending } from "./sending";
import { Time } from "./Time";
import { isForPerson, sayWhatHelps, sayWhy } from "./whyPaused";
import "./paused.css";

interface Props {
  agent: Agent;
  /** The name of the agent in its run. */
  name: string;
}

/**
 * Why an agent is paused and until when, or what a person has to do, and the button that
 * ends the pause. Whoever reads it need not know what an agent or a provider is.
 */
export function Paused({ agent, name }: Props) {
  if (agent.state !== "paused") return null;
  // What was said about one pause does not hold for the next.
  const pause = `${agent.id} ${String(agent.pause_reason)} ${String(agent.goes_on_at)}`;
  return <Pause key={pause} agent={agent} name={name} />;
}

function Pause({ agent, name }: Props) {
  const { paused_since: since, goes_on_at: until, pause_reason: reason } = agent;
  const { sending, failed, send } = useSending();
  const [over, setOver] = useState(false);
  const mayAct = useMay("operate");

  async function goOn() {
    try {
      await post(`/api/agents/${encodeURIComponent(agent.id)}/go-on`);
    } catch (error) {
      if (!(error instanceof RefusedError) || error.status !== 409) throw error;
      // The server or another person was faster. The page hears of it in a moment.
      setOver(true);
    }
  }

  return (
    <div className="paused" role="status">
      {over ? (
        <p>The pause is over already.</p>
      ) : (
        <>
          {isForPerson(reason) && <p>{sayWhy(reason)}</p>}
          <p>
            The model has given no answer
            {since !== null && (
              <>
                {" "}
                since <Time value={since} />
              </>
            )}
            .{isForPerson(reason) && ` ${sayWhatHelps(reason)}`}
            {until !== null && (
              <>
                {" "}
                The work goes on by itself at <Time value={until} />.
              </>
            )}
          </p>
          {mayAct && (
            <Button
              small
              aria-label={`Let ${name} go on now`}
              disabled={sending}
              onClick={() => void send(goOn)}
            >
              Go on now
            </Button>
          )}
          {failed !== null && <p role="alert">{failed}</p>}
        </>
      )}
    </div>
  );
}
