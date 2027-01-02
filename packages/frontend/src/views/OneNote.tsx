import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button, Buttons, HintedButton } from "../blocks/Button";
import { Fact, Facts, Written } from "../blocks/Card";
import { Unfold } from "../blocks/Unfold";
import { canChangeMemory, newestDecision, undoDecision } from "../live/memory";
import { takeNoteBack } from "../live/notes";
import { useMay } from "./access";
import { useActing } from "./acting";
import { showHidden } from "./hidden";
import "./memory.css";
import { NoteForm } from "./NoteForm";
import { knownOf } from "./ofPoints";
import { usePersons } from "./persons";
import { sayPoint } from "./sayPoint";
import { shortOf } from "./short";
import { StoryOf } from "./StoryOf";
import { Time } from "./Time";
import { UndoStep } from "./WhatToDo";

interface Props {
  note: Point;
  project: Project;
  /** Open from the start. */
  open?: boolean;
}

/**
 * One note of the coordinator, by its first line. It opens to its words, to what was done
 * with it and to what a person can do.
 */
export function OneNote({ open = false, ...props }: Props) {
  const { note } = props;
  return (
    <Unfold
      text={showHidden(shortOf(note.text))}
      about={<LastChange note={note} />}
      open={open}
      onDemand
    >
      <Opened {...props} />
    </Unfold>
  );
}

/** Who changed a note last, and when. */
function LastChange({ note: { state, steps } }: { note: Point }) {
  const { inside } = usePersons();
  const last = steps.at(-1);
  if (last === undefined) return null;
  const did =
    state === "taken_back" ? "Taken back" : last.what === "written" ? "Written" : "Changed";
  return (
    <>
      {did} by {last.by === "person" ? inside(last.by_user) : "the coordinator"},{" "}
      <Time value={last.time} />
    </>
  );
}

function Opened({ note, project }: Omit<Props, "open">) {
  const [changing, setChanging] = useState(false);
  const mayChange = useMay("own");
  if (changing) {
    return (
      <NoteForm
        project={project}
        note={note}
        close={() => {
          setChanging(false);
        }}
      />
    );
  }
  const canChange = mayChange && canChangeMemory(project);
  const isInUse = note.state === "in_use";
  const known = knownOf([note], []);
  const newest = newestDecision(note);
  // To take back that it was written is to remove it. A button below does that.
  const canUndo = canChange && isInUse && newest?.what !== "written";
  return (
    <>
      <Written>{showHidden(note.text)}</Written>
      <Facts>
        <Fact name="Number">{note.id}</Fact>
        <Fact name="History">
          <StoryOf point={note} known={known} undo={canUndo && <UndoStep entry={note} />} />
        </Fact>
      </Facts>
      {canChange && isInUse && (
        <WhileInUse
          note={note}
          change={() => {
            setChanging(true);
          }}
        />
      )}
      {canChange && !isInUse && newest !== null && <PutBack note={note} />}
    </>
  );
}

function WhileInUse({ note, change }: { note: Point; change: () => void }) {
  const { busy, failed, act } = useActing(note);
  return (
    <div className="todo">
      <Buttons>
        <Button small disabled={busy} onClick={change}>
          Change
        </Button>
        <Button
          small
          disabled={busy}
          onClick={() => {
            act(async () => {
              await takeNoteBack(note.id);
              return { words: `Removed. ${sayPoint(note)}`, points: [note.id] };
            });
          }}
        >
          Remove
        </Button>
      </Buttons>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}

/** A note that was taken back comes back with the words that it had. */
function PutBack({ note }: { note: Point }) {
  const { busy, failed, act } = useActing(note);
  return (
    <div className="todo">
      <HintedButton
        small
        disabled={busy}
        hint="The coordinator gets it again in its next run."
        onClick={() => {
          act(async () => {
            await undoDecision(note.id);
            return { words: `In use again. ${sayPoint(note)}` };
          });
        }}
      >
        Use it again
      </HintedButton>
      {failed !== null && <p role="alert">{failed}</p>}
    </div>
  );
}
