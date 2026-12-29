import { useId, useState } from "react";
import type { SubmitEvent } from "react";

import { post } from "../api/post";
import { useSending } from "./sending";

interface Props {
  agentId: string;
  /** The name of the agent, when it does not stand beside. */
  name?: string;
  question: string;
}

/** The question of the first agent of a run, with a field for the answer. */
export function Question({ agentId, name, question }: Props) {
  const id = useId();
  const [answer, setAnswer] = useState("");
  // The question goes away when the server says that the agent changed.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();

  function give(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      await post(`/api/agents/${encodeURIComponent(agentId)}/answer`, { answer });
      setSent(true);
    });
  }

  return (
    <form className="form question" onSubmit={give}>
      <h3>{name === undefined ? "The agent asks you" : `The agent ${name} asks you`}</h3>
      <pre>{question}</pre>
      <label htmlFor={id}>Answer</label>
      <textarea
        id={id}
        rows={3}
        // The limit of a text in the contract of the server.
        maxLength={16_000}
        value={answer}
        onChange={(changed) => {
          setAnswer(changed.target.value);
        }}
      />
      <button type="submit" disabled={sending || sent || answer.trim() === ""}>
        Send the answer
      </button>
      {failed !== null && <p role="alert">The answer could not be sent. {failed}</p>}
    </form>
  );
}
