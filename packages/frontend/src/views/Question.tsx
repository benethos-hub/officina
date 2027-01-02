import { useState } from "react";
import type { ReactNode } from "react";

import { post } from "../api/post";
import { Ask } from "../blocks/Ask";
import type { Step } from "../blocks/PageHead";
import { TextField } from "../blocks/TextField";
import { useMay } from "./access";
import { useFilesIn } from "./heldFiles";
import { useSending } from "./sending";
import { Time } from "./Time";

export interface Asked {
  /** The way to what asks. Left out on the page of what asks. */
  way?: Step[] | undefined;
  /** Who asks and since when. */
  since?: ReactNode;
  /** Who else can answer. */
  note?: string | undefined;
}

/** Who asks and since when, as a card says it. */
export function AskedSince({ agent, at }: { agent: string; at: string }) {
  return (
    <>
      {agent} asks, since <Time value={at} />
    </>
  );
}

interface Props extends Asked {
  agentId: string;
  /** The name of the agent, when it does not stand beside. */
  name?: string;
  question: string;
  /** The project that the agent works in, or null in a chat. */
  projectId: string | null;
}

/** The question of an agent to a person, with a field for the answer. */
export function Question(props: Props) {
  const { agentId, name, question, projectId, way, since, note } = props;
  const [answer, setAnswer] = useState("");
  // The question goes away when the server says that the agent changed.
  const [sent, setSent] = useState(false);
  const { sending, failed, send } = useSending();
  const files = useFilesIn(projectId);
  const mayAnswer = useMay("operate");
  const who = name === undefined ? "The agent" : `The agent ${name}`;

  function give() {
    void send(async () => {
      const body = files.ids.length === 0 ? { answer } : { answer, attachments: files.ids };
      await post(`/api/agents/${encodeURIComponent(agentId)}/answer`, body);
      setSent(true);
      files.sent();
    });
  }

  return (
    <Ask label={`A question of ${name ?? "the agent"}`} way={way} since={since}>
      <h3>{mayAnswer ? `${who} asks you` : `${who} asks`}</h3>
      <p className="asked">{question}</p>
      {note !== undefined && <p className="hint">{note}</p>}
      {mayAnswer && (
        <>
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
          files={files.field}
        />
        {files.about !== undefined && <p className="hint">{files.about}</p>}
        </>
      )}
    </Ask>
  );
}
