import { useState } from "react";

import type { ProjectFile } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { FilePick, Form } from "../blocks/Form";
import { MAX_FILE, saveFile, sideOf } from "../live/files";
import { sayWhatStays } from "./copies";
import { endingOf } from "./fileName";
import { useSending } from "./sending";
import { saySize, whyTooLarge } from "./size";

interface Props {
  projectId: string;
  /** The newest version of the file. */
  file: ProjectFile;
  /** Close the form. */
  close: () => void;
}

/** The form that gives a file its next version. The name stays, whatever is picked. */
export function NewVersion({ projectId, file, close }: Props) {
  const [picked, setPicked] = useState<File | null>(null);
  const { sending, failed, send } = useSending();
  const wrong = picked === null ? null : whyTooLarge(picked.size);
  const next = String(file.version + 1);

  function save() {
    // The Enter key sends a form whose button is switched off.
    if (picked === null || wrong !== null) return;
    void send(async () => {
      await saveFile(projectId, file.name, picked, sideOf(file));
      close();
    });
  }

  return (
    <Form label={`A new version of ${file.name}`} send={save}>
      <FilePick
        label="File"
        pick={setPicked}
        hint={
          `It becomes version ${next} of ${file.name}. A file has at most ${saySize(MAX_FILE)}.` +
          sayWhatStays(file)
        }
      />
      {picked !== null && endingOf(picked.name) !== endingOf(file.name) && (
        <p className="hint">
          The picked file has another ending. It is kept as {file.name}, and programs go by
          that name.
        </p>
      )}
      {wrong !== null && <p role="alert">{wrong}</p>}
      <Buttons>
        <Button
          look="main"
          small
          type="submit"
          disabled={sending || picked === null || wrong !== null}
        >
          {sending ? "Saving" : "Save the version"}
        </Button>
        <Button small onClick={close}>
          Cancel
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
