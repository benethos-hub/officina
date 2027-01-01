import { useState } from "react";

import { RefusedError, post } from "../api/post";
import type { Agent } from "../api/types";
import { Button } from "../blocks/Button";
import { useSending } from "./sending";
import { Time } from "./Time";
import "./paused.css";

interface Props {
  agent: Agent;
  /** The name of the agent in its run. */
  name: string;
}

/**
 * Why an agent is paused and until when, and the button that ends the pause. Whoever reads
 * it need not know what an agent or a provider is.
 */
export function Paused({ agent, name }: Props) {
  if (agent.state !== "paused") return null;
  // What was said about one pause does not hold for the next.
  return <Pause key={`${agent.id} ${String(agent.goes_on_at)}`} agent={agent} name={name} />;
}

function Pause({ agent, name }: Props) {
  const { paused_since: since, goes_on_at: until } = agent;
  const { sending, failed, send } = useSending();
  const [over, setOver] = useState(false);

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
          <p>
            The model has given no answer
            {since !== null && (
              <>
                {" "}
                since <Time value={since} />
              </>
            )}
            .
            {until !== null && (
              <>
                {" "}
                The work goes on by itself at <Time value={until} />.
              </>
            )}
          </p>
          <Button
            small
            aria-label={`Let ${name} go on now`}
            disabled={sending}
            onClick={() => void send(goOn)}
          >
            Go on now
          </Button>
          {failed !== null && <p role="alert">{failed}</p>}
        </>
      )}
    </div>
  );
}
