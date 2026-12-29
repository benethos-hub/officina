import { useState } from "react";
import type { SubmitEvent } from "react";

import type { Note } from "../api/types";
import { MAX_NOTE, removeNote, useNotes, writeNote } from "../live/notes";
import { useSending } from "./sending";
import { Time } from "./Time";

/** The notes of the coordinator, with a way to write, change and remove them. */
export function Notes({ projectId }: { projectId: string }) {
  const notes = useNotes(projectId);
  const [adding, setAdding] = useState(false);
  return (
    <section className="card pad" aria-label="Notes of the coordinator">
      <h2>Notes of the coordinator</h2>
      {notes?.length === 0 && <p className="lead">None yet.</p>}
      <ul className="list">
        {notes?.map((note) => (
          <One key={note.name} projectId={projectId} note={note} />
        ))}
      </ul>
      {adding ? (
        <Fields
          projectId={projectId}
          done={() => {
            setAdding(false);
          }}
        />
      ) : (
        <button
          type="button"
          onClick={() => {
            setAdding(true);
          }}
        >
          New note
        </button>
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
      <li>
        <Fields
          projectId={projectId}
          note={note}
          done={() => {
            setChanging(false);
          }}
        />
      </li>
    );
  }
  return (
    <li>
      <details>
        <summary>{note.name}</summary>
        <p className="quoted">{note.text}</p>
        <p className="hint">
          {note.written_by === "person" ? "By a person" : "By the coordinator"},{" "}
          <Time value={note.written_at} />
        </p>
        <span className="marks">
          <button
            type="button"
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </button>
          <button
            type="button"
            disabled={sending}
            onClick={() => void send(() => removeNote(projectId, note.name))}
          >
            Remove
          </button>
        </span>
        {failed !== null && <p role="alert">{failed}</p>}
      </details>
    </li>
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

  function keep(submitted: SubmitEvent) {
    submitted.preventDefault();
    void send(async () => {
      await writeNote(projectId, name, text);
      done();
    });
  }

  return (
    <form className="form" onSubmit={keep}>
      {note === undefined ? (
        <input
          aria-label="Name of the note"
          placeholder="Name"
          className="wide"
          required
          maxLength={60}
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          title="Small letters and digits, with single hyphens between them."
          value={name}
          onChange={(changed) => {
            setName(changed.target.value);
          }}
        />
      ) : (
        <span className="title">{note.name}</span>
      )}
      <textarea
        aria-label="Text of the note"
        rows={8}
        maxLength={MAX_NOTE}
        value={text}
        onChange={(changed) => {
          setText(changed.target.value);
        }}
      />
      <span className="marks">
        <button type="submit" disabled={sending || name === "" || text.trim() === ""}>
          Keep
        </button>
        <button type="button" onClick={done}>
          Cancel
        </button>
      </span>
      {failed !== null && <p role="alert">{failed}</p>}
    </form>
  );
}
