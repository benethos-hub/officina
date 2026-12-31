import { useState } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Card, Written } from "../blocks/Card";
import { Area, Form } from "../blocks/Form";
import { MAX_RULES } from "../live/settings";
import type { Keep } from "./keep";
import { useSending } from "./sending";

interface Props {
  rules: string;
  /** Null for a user who may not change the settings. */
  keep: Keep | null;
}

/** The writing rules for all projects, with a way to change them. */
export function WritingRules({ rules, keep }: Props) {
  const [draft, setDraft] = useState<string | null>(null);
  const { sending, failed, send } = useSending();

  function save() {
    if (keep === null) return;
    void send(async () => {
      await keep({ writing_rules: (draft ?? "").trim() });
      setDraft(null);
    });
  }

  return (
    <Card
      title="Writing rules"
      tools={
        keep !== null &&
        draft === null && (
          <Button
            small
            onClick={() => {
              setDraft(rules);
            }}
          >
            Edit
          </Button>
        )
      }
    >
      {draft === null && (rules === "" ? <p>None yet.</p> : <Written>{rules}</Written>)}
      {draft !== null && (
        <Form label="Change the writing rules" send={save}>
          <Area
            label="Writing rules"
            value={draft}
            change={setDraft}
            rows={8}
            maxLength={MAX_RULES}
            hint={`${draft.length.toLocaleString()} of ${MAX_RULES.toLocaleString()} characters.`}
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
        Every agent gets them, before the instructions of its project. Where the two differ,
        the project counts.
      </p>
    </Card>
  );
}
