import { useState } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";
import { TextField } from "../blocks/TextField";
import { useFilesIn } from "./heldFiles";
import { OnTheWay } from "./OnTheWay";
import { useSending } from "./sending";

/** The limit of a message in the contract of the server. */
const MOST = 8_000;

interface Props {
  agent: Agent;
  /** The name of the agent in its run. */
  name: string;
  /** The project that the agent works in, or null in a chat. */
  projectId: string | null;
  /** The field of a page. Without it the field stands in the card of a run. */
  alone?: boolean;
}

/** The field to write to an agent that is not at its end. */
export function MessageField({ agent, name, projectId, alone = false }: Props) {
  const [text, setText] = useState("");
  const { sending, failed, send } = useSending();
  const files = useFilesIn(projectId);
  const hint = `${whenItArrives(agent)}${files.about === undefined ? "" : ` ${files.about}`}`;

  function write() {
    void send(async () => {
      const body = files.ids.length === 0 ? { text } : { text, attachments: files.ids };
      await post(`/api/agents/${encodeURIComponent(agent.id)}/messages`, body);
      setText("");
      files.sent();
    });
  }

  if (alone) {
    return (
      <TextField
        label={`Message to ${name}`}
        placeholder={`Write to ${name}.`}
        text={text}
        change={setText}
        send={write}
        button="Send"
        sending={sending}
        most={MOST}
        hint={hint}
        failed={failed}
        files={files.field}
      />
    );
  }
  return (
    <div className="message">
      <OnTheWay messages={agent.messages} />
      <TextField
        inCard
        label={`Message to ${name}`}
        placeholder={`Message to ${name}`}
        text={text}
        change={setText}
        send={write}
        button="Send"
        sending={sending}
        most={MOST}
        failed={failed}
        files={files.field}
      />
      <p className="hint">{hint}</p>
    </div>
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
