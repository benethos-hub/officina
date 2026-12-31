import { useState } from "react";

import { MAX_TEXT, changeText } from "../api/me";
import { Button, Buttons } from "../blocks/Button";
import { Card, Written } from "../blocks/Card";
import { Area, Form } from "../blocks/Form";
import { useSending } from "./sending";

/** What the agents of a person are told about how that person wants to work. */
export function OwnText({ text, changed }: { text: string; changed: () => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await changeText((draft ?? "").trim());
      setDraft(null);
      changed();
    });
  }

  return (
    <Card
      title="For your agents"
      tools={
        draft === null && (
          <Button
            small
            aria-label="Change the text for your agents"
            onClick={() => {
              setDraft(text);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {draft === null ? (
        <>
          {text === "" ? (
            <p>Nothing yet. Write here how you like an answer, or what you know already.</p>
          ) : (
            <Written>{text}</Written>
          )}
        </>
      ) : (
        <Form label="Change the text for your agents" send={keep}>
          <Area
            label="Text for your agents"
            value={draft}
            change={setDraft}
            rows={6}
            maxLength={MAX_TEXT}
          />
          {failed !== null && <p role="alert">{failed}</p>}
          <Buttons>
            <Button look="main" type="submit" disabled={sending}>
              Keep
            </Button>
            <Button
              onClick={() => {
                setDraft(null);
              }}
            >
              Cancel
            </Button>
          </Buttons>
        </Form>
      )}
      <p className="hint">
        Every agent of a run that you start gets this text. A run that the coordinator starts
        has none. Where a project says something else, the project counts.
      </p>
    </Card>
  );
}
