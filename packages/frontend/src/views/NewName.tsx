import { useState } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Form, Input } from "../blocks/Form";
import { MAX_NAME, whyNot } from "./fileName";
import { useSending } from "./sending";

interface Props {
  /** The name that the file had. Another file has it now. */
  name: string;
  /** Bring the file back under the name that a person gave. */
  send: (name: string) => Promise<void>;
  cancel: () => void;
}

/** Asks for another name for a removed file, since its own is taken. */
export function NewName({ name: before, send: bring, cancel }: Props) {
  const [name, setName] = useState(before);
  const { sending, failed, send } = useSending();
  const wrong = name === before ? null : whyNot(name);
  const cannot = name === before || wrong !== null;
  return (
    <Form
      label={`Bring ${before} back under another name`}
      send={() => {
        // The Enter key sends a form whose button is switched off.
        if (!cannot) void send(() => bring(name));
      }}
    >
      <Input
        label="New name"
        value={name}
        change={setName}
        maxLength={MAX_NAME}
        hint={`Another file is named ${before} now. Give this one another name.`}
      />
      {wrong !== null && <p role="alert">{wrong}</p>}
      {failed !== null && <p role="alert">{failed}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || cannot}>
          Bring it back
        </Button>
        <Button onClick={cancel}>Cancel</Button>
      </Buttons>
    </Form>
  );
}
