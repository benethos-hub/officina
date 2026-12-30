import { useState } from "react";

import type { Note } from "../api/types";
import { Button, Buttons } from "../blocks/Button";
import { Fold } from "../blocks/Fold";
import { Area, Form, Input } from "../blocks/Form";
import { Link } from "../blocks/Link";
import { MAX_NOTE, removeNote, useNotes, writeNote } from "../live/notes";
import { memoryAddress } from "./address";
import { Removing } from "./Removing";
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
          taken={notes?.map((note) => note.name) ?? []}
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
      <p className="hint">
        Only the coordinator reads them. What the agents of every thread have to know belongs
        in <Link href={memoryAddress(projectId)}>the memory</Link>.
      </p>
    </section>
  );
}

function One({ projectId, note }: { projectId: string; note: Note }) {
  const [changing, setChanging] = useState(false);
  const [changed, setChanged] = useState(false);
  const [removing, setRemoving] = useState(false);
  if (changing) {
    return (
      <Fields
        projectId={projectId}
        note={note}
        done={() => {
          setChanging(false);
          setChanged(true);
        }}
      />
    );
  }
  return (
    // It was open when a person began to change it.
    <Fold summary={note.name} open={changed}>
      <p className="quoted">{note.text}</p>
      <p className="hint">
        {note.written_by === "person" ? "By a person" : "By the coordinator"},{" "}
        <Time value={note.written_at} />
      </p>
      <Buttons>
        <Button
          small
          aria-label={`Change ${note.name}`}
          onClick={() => {
            setChanging(true);
          }}
        >
          Change
        </Button>
        <Button
          small
          aria-label={`Remove ${note.name}`}
          aria-expanded={removing}
          onClick={() => {
            setRemoving(!removing);
          }}
        >
          Remove
        </Button>
      </Buttons>
      {removing && (
        <Removing
          small
          question={`Remove the note ${note.name}? Nobody can take that back.`}
          button="Remove the note"
          remove={() => removeNote(projectId, note.name)}
          keep={() => {
            setRemoving(false);
          }}
        />
      )}
    </Fold>
  );
}

interface FieldsProps {
  projectId: string;
  /** The note to change. Without one a new note is written. */
  note?: Note;
  /** The names that a new note cannot have. The server would write over the old one. */
  taken?: string[];
  done: () => void;
}

function Fields({ projectId, note, taken = [], done }: FieldsProps) {
  const [name, setName] = useState(note?.name ?? "");
  const [text, setText] = useState(note?.text ?? "");
  const { sending, failed, send } = useSending();
  const exists = taken.includes(name);

  function keep() {
    // The Enter key sends a form whose button is switched off.
    if (exists) return;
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
      {exists && <p role="alert">A note of this name exists. Change it where it stands.</p>}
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
          disabled={sending || exists || name === "" || text.trim() === ""}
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
