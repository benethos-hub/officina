import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Area, Form } from "../blocks/Form";
import { changeEntry } from "../live/memory";
import { MAX_NOTE, writeNote } from "../live/notes";
import { useActing } from "./acting";
import { sayPoint } from "./sayPoint";

interface Props {
  project: Project;
  /** The note to change. Without one a new note is written. */
  note?: Point;
  /** Close the form. */
  close: () => void;
}

/** The field to write a note for the coordinator or to change the words of one. */
export function NoteForm({ project, note, close }: Props) {
  const [text, setText] = useState(note?.text ?? "");
  const { busy, failed, act } = useActing(note ?? project);
  const isNew = note === undefined;
  const words = text.trim();

  function keep() {
    act(async () => {
      const number = isNew ? await writeNote(project.id, words) : note.id;
      if (!isNew) await changeEntry(number, { text: words });
      close();
      const said = sayPoint({ kind: "note", text: words });
      return { words: `${isNew ? "Written" : "Changed"}. ${said}`, points: [number] };
    });
  }

  return (
    <Form label={isNew ? "A new note" : "Change the note"} send={keep}>
      <Area
        label="What the coordinator should know"
        value={text}
        change={setText}
        rows={8}
        required
        maxLength={MAX_NOTE}
        hint="When a run begins, the coordinator gets the first line of every note. It reads the rest when it needs it."
      />
      <Buttons>
        <Button
          look="main"
          small={!isNew}
          type="submit"
          // The server notes nothing then, and an undo would take back what was before.
          disabled={busy || words === "" || words === note?.text}
        >
          {isNew ? "Write the note" : "Keep the words"}
        </Button>
        <Button small={!isNew} onClick={close}>
          Cancel
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
