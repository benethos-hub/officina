import { useState } from "react";
import type { SubmitEvent } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";
import { OnTheWay } from "./OnTheWay";
import { useSending } from "./sending";

interface Props {
  agent: Agent;
  /** The name of the agent in its run. */
  name: string;
}

/** The field to write to an agent that is not at its end. */
export function MessageField({ agent, name }: Props) {
  const [text, setText] = useState("");
  const { sending, failed, send } = useSending();

  function write(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      await post(`/api/agents/${encodeURIComponent(agent.id)}/messages`, { text });
      setText("");
    });
  }

  return (
    <form className="message" onSubmit={write}>
      <OnTheWay messages={agent.messages} />
      <span className="sendbar">
        <input
          aria-label={`Message to ${name}`}
          placeholder={`Message to ${name}`}
          // The limit of a message in the contract of the server.
          maxLength={8_000}
          value={text}
          onChange={(changed) => {
            setText(changed.target.value);
          }}
        />
        <button type="submit" disabled={sending || text.trim() === ""}>
          Send
        </button>
      </span>
      <p className="hint">{whenItArrives(agent)}</p>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}

function whenItArrives(agent: Agent): string {
  if (agent.commands.length > 0) return "It arrives together with your verdict.";
  if (agent.question !== null) return "It arrives together with the answer.";
  if (agent.state === "waiting") {
    return "The agent waits for others. It arrives together with their results.";
  }
  return "The agent reads it before its next request to the model.";
}
