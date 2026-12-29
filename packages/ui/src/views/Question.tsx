import { useState } from "react";
import type { SubmitEvent } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";

/** The question of the first agent of a run, with a field for the answer. */
export function Question({ agent }: { agent: Agent }) {
  const [answer, setAnswer] = useState("");
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send(submitted: SubmitEvent) {
    submitted.preventDefault();
    setSending(true);
    setFailed(false);
    try {
      // The question goes away when the server says that the agent changed.
      await post(`/api/agents/${encodeURIComponent(agent.id)}/answer`, { answer });
    } catch {
      setFailed(true);
      setSending(false);
    }
  }

  return (
    <form className="form question" onSubmit={(submitted) => void send(submitted)}>
      <h3>The agent asks you</h3>
      <pre>{agent.question}</pre>
      <label htmlFor="answer">Answer</label>
      <textarea
        id="answer"
        rows={3}
        // The limit of a text in the contract of the server.
        maxLength={16_000}
        value={answer}
        onChange={(changed) => {
          setAnswer(changed.target.value);
        }}
      />
      <button type="submit" disabled={sending || answer.trim() === ""}>
        Send the answer
      </button>
      {failed && <p role="alert">The answer could not be sent.</p>}
    </form>
  );
}
