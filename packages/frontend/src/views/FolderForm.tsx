import { useState } from "react";

import { Button, Buttons } from "../blocks/Button";
import { Form, Input } from "../blocks/Form";
import { addFolder } from "../live/foldersAndLinks";
import { MAX_NAME, whyNot } from "./folderNames";
import { useSending } from "./sending";

interface Props {
  projectId: string;
  /** The names of the folders that the project has. */
  taken: string[];
  /** Close the form. */
  close: () => void;
}

/** The form that names one more folder at the workers. */
export function FolderForm({ projectId, taken, close }: Props) {
  const [text, setText] = useState("");
  const { sending, failed, send } = useSending();
  const name = text.trim();
  const wrong = whyNot(name, taken);
  const canAdd = name !== "" && wrong === null;

  function add() {
    // The Enter key sends a form whose button is switched off.
    if (!canAdd) return;
    void send(async () => {
      await addFolder(projectId, name);
      close();
    });
  }

  return (
    <Form label="A new folder" send={add}>
      <Input
        label="Name"
        value={text}
        change={setText}
        short
        maxLength={MAX_NAME}
        placeholder="plans"
        hint="The folder lies at the workers, under this name in their folder for folders. Every agent of the project can read all that is in it, and can pass it on in an answer, a file or a commit."
      />
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button look="main" type="submit" disabled={sending || !canAdd}>
          Add the folder
        </Button>
        <Button onClick={close}>Cancel</Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
