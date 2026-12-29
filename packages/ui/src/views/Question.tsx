import { useState } from "react";
import type { ReactNode } from "react";

import { post } from "../api/post";
import { Ask } from "../blocks/Ask";
import type { Step } from "../blocks/PageHead";
import { TextField } from "../blocks/TextField";
import { useSending } from "./sending";

export interface Asked {
  /** The way to what asks. Left out on the page of what asks. */
  way?: Step[] | undefined;
  /** Who asks and since when. */
  since?: ReactNode;
  /** Who else can answer. */
  note?: string | undefined;
}

interface Props extends Asked {
  agentId: string;
  /** The name of the agent, when it does not stand beside. */
  name?: string;
  question: string;
}

/** The question of an agent to a person, with a field for the answer. */
export function Question({ agentId, name, question, way, since, note }: Props) {
  const [answer, setAnswer] = useState("");
  // The question goes away when the server says that the agent changed.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();

  function give() {
    void send(async () => {
      await post(`/api/agents/${encodeURIComponent(agentId)}/answer`, { answer });
      setSent(true);
    });
  }

  return (
    <Ask label={`A question of ${name ?? "the agent"}`} way={way} since={since}>
      <h3>{name === undefined ? "The agent asks you" : `The agent ${name} asks you`}</h3>
      <p className="asked">{question}</p>
      {note !== undefined && <p className="hint">{note}</p>}
      <TextField
        inCard
        label="Answer"
        placeholder="Your answer"
        text={answer}
        change={setAnswer}
        send={give}
        button="Send the answer"
        sending={sending || sent}
        // The limit of a text in the contract of the server.
        most={16_000}
        failed={failed === null ? null : `The answer could not be sent. ${failed}`}
      />
    </Ask>
  );
}
