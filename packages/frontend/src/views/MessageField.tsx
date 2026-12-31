import { useEffect, useEffectEvent, useState } from "react";

import { post } from "../api/post";
import type { Agent } from "../api/types";
import { Button } from "../blocks/Button";
import { TextField } from "../blocks/TextField";
import { hasEnded, sayEnded } from "./atWork";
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
  /** Another agent of the run can take a message. */
  others: boolean;
  /**
   * Called when something stands in the field, and when it is empty again. As long as
   * something stands there, no other agent takes the place of this one by itself.
   */
  hold: (holds: boolean) => void;
  /** Put the text into the field for the next task. Left out while the run goes on. */
  offer?: ((text: string) => void) | undefined;
}

/** The field to write to an agent. A text that its agent cannot take any more stays there. */
export function MessageField(props: Props) {
  const { agent, name, projectId, alone = false, others, hold, offer } = props;
  const [text, setText] = useState("");
  const { sending, failed, send } = useSending();
  const files = useFilesIn(projectId);
  const hint = `${whenItArrives(agent)}${files.about === undefined ? "" : ` ${files.about}`}`;
  const barred = hasEnded(agent)
    ? `${sayEnded(name)}${others ? " Pick another one to send your text there." : ""}`
    : undefined;
  const holds = text !== "" || files.field.held.length > 0;
  const tell = useEffectEvent(hold);

  useEffect(() => {
    tell(holds);
  }, [holds]);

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
        barred={barred}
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
        barred={barred}
        failed={failed}
        files={files.field}
      />
      {barred === undefined && <p className="hint">{hint}</p>}
      {offer !== undefined && text.trim() !== "" && (
        <div className="marks">
          <Button
            small
            disabled={sending}
            onClick={() => {
              offer(text);
              setText("");
            }}
          >
            Use it as the next task
          </Button>
          {files.field.held.length > 0 && <small>Its files stay here.</small>}
        </div>
      )}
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
