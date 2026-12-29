import { useState } from "react";

import type { Note } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Fold } from "../blocks/Fold";
import { Area, Form, Input } from "../blocks/Form";
import { MAX_NOTE, removeNote, useNotes, writeNote } from "../live/notes";
import { useSending } from "./sending";
import { Time } from "./Time";
import "./turn.css";

/** The notes of the coordinator, with a way to write, change and remove them. */
export function Notes({ projectId }: { projectId: string }) {
  const notes = useNotes(projectId);
  const [adding, setAdding] = useState(false);
  return (
    <section aria-label="Notes of the coordinator">
      <h2>Notes of the coordinator</h2>
      {notes?.length === 0 && <p className="none">None yet.</p>}
      {notes?.map((note) => (
        <One key={note.name} projectId={projectId} note={note} />
      ))}
      {adding ? (
        <Fields
          projectId={projectId}
          done={() => {
            setAdding(false);
          }}
        />
      ) : (
        <Button
          small
          onClick={() => {
            setAdding(true);
          }}
        >
          New note
        </Button>
      )}
      <p className="hint">The coordinator reads them in its later runs.</p>
    </section>
  );
}

function One({ projectId, note }: { projectId: string; note: Note }) {
  const [changing, setChanging] = useState(false);
  const { sending, failed, send } = useSending();
  if (changing) {
    return (
      <Fields
        projectId={projectId}
        note={note}
        done={() => {
          setChanging(false);
        }}
      />
    );
  }
  return (
    <Fold summary={note.name}>
      <p className="quoted">{note.text}</p>
      <p className="hint">
        {note.written_by === "person" ? "By a person" : "By the coordinator"},{" "}
        <Time value={note.written_at} />
      </p>
      <Buttons>
        <Button
          small
          onClick={() => {
            setChanging(true);
          }}
        >
          Change
        </Button>
        <Button
          small
          disabled={sending}
          onClick={() => void send(() => removeNote(projectId, note.name))}
        >
          Remove
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Fold>
  );
}

interface FieldsProps {
  projectId: string;
  /** The note to change. Without one a new note is written. */
  note?: Note;
  done: () => void;
}

function Fields({ projectId, note, done }: FieldsProps) {
  const [name, setName] = useState(note?.name ?? "");
  const [text, setText] = useState(note?.text ?? "");
  const { sending, failed, send } = useSending();

  function keep() {
    void send(async () => {
      await writeNote(projectId, name, text);
      done();
    });
  }

  return (
    <Form label={note === undefined ? "A new note" : `The note ${note.name}`} send={keep}>
      {note === undefined ? (
        <Input
          label="Name of the note"
          value={name}
          change={setName}
          required
          maxLength={60}
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          title="Small letters and digits, with single hyphens between them."
        />
      ) : (
        <b>{note.name}</b>
      )}
      <Area
        label="Text of the note"
        value={text}
        change={setText}
        rows={8}
        maxLength={MAX_NOTE}
      />
      <Buttons>
        <Button
          look="main"
          small
          type="submit"
          disabled={sending || name === "" || text.trim() === ""}
        >
          Keep
        </Button>
        <Button small onClick={done}>
          Cancel
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </Form>
  );
}
