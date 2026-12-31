import { useState } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Form, Input } from "../blocks/Form";
import { MAX_LANGUAGE } from "../live/settings";
import type { Keep } from "./keep";
import { useSending } from "./sending";

interface Props {
  language: string;
  /** Null for a user who may not change the settings. */
  keep: Keep | null;
}

/** The language in which an agent answers a person, with a way to change it. */
export function AnswerLanguage({ language, keep }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

  function save() {
    if (keep === null) return;
    void send(async () => {
      await keep({ answer_language: (draft ?? "").trim() });
      setDraft(null);
    });
  }

  return (
    <Card
      title="Language of the answers"
      tools={
        keep !== null &&
        draft === null && (
          <Button
            small
            onClick={() => {
              setDraft(language);
            }}
          >
            Change
          </Button>
        )
      }
    >
      {draft === null && (
        <p>{language === "" ? "None is set. An agent chooses it by itself." : language}</p>
      )}
      {draft !== null && (
        <Form label="Change the language of the answers" send={save}>
          <Input
            label="Language"
            value={draft}
            change={setDraft}
            short
            maxLength={MAX_LANGUAGE}
            placeholder="such as German"
          />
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
          {failed !== null && <p role="alert">{failed}</p>}
        </Form>
      )}
      <p className="hint">
        It holds for the agents that a person talks to, such as the one of a chat and the
        coordinator. Code and commits do not follow it.
      </p>
    </Card>
  );
}
