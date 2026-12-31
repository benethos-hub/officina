import { useState } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Area, Form } from "../blocks/Form";
import { MAX_KEEP } from "../live/compaction";
import { useSending } from "./sending";

interface Props {
  /** What the form is for, as "Compact the history of 2 engineer". */
  label: string;
  /** When it happens, in a sentence. */
  when: string;
  /** Ask for it. Throws `RefusedError` when the server does not take the wish. */
  ask: (keep: string) => Promise<void>;
  /** The server takes words on what to keep. */
  takesWords?: boolean;
  /** Put the form away. */
  done: () => void;
}

/** The form with a few words on what a summary has to keep. It can stay empty. */
export function KeepForm({ label, when, ask, takesWords = true, done }: Props) {
  const [words, setWords] = useState("");
  const { sending, failed, send } = useSending();
  return (
    <Form
      label={label}
      send={() => {
        void send(async () => {
          await ask(words);
          done();
        });
      }}
    >
      {takesWords && (
        <Area
          label="What to keep"
          hint="A few words for the summary. You can leave it empty."
          value={words}
          change={setWords}
          rows={3}
          maxLength={MAX_KEEP}
        />
      )}
      <Buttons>
        <Button look="main" small type="submit" disabled={sending}>
          Compact
        </Button>
        <Button small onClick={done}>
          Cancel
        </Button>
      </Buttons>
      <p className="hint">{when} This page keeps everything that stands on it.</p>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
