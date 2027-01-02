import { useState } from "react";

import type { Point, Project } from "../api/types";
import { Button } from "../blocks/Button";
import { Card } from "../blocks/Card";
import { Count } from "../blocks/Chip";
import { Loading } from "../blocks/Loading";
import { LongList, useSoFar } from "../blocks/LongList";
import { None, Section } from "../blocks/Page";
import { Unfolds } from "../blocks/Unfold";
import { canChangeMemory } from "../live/memory";
import { useNotes } from "../live/notes";
import { useMay } from "./access";
import { NoteForm } from "./NoteForm";
import { OneNote } from "./OneNote";

interface Props {
  project: Project;
  /** The words that a person looks for. */
  words: string;
  /** A link led here, and everything above has its height. */
  led: boolean;
}

/** The notes of the coordinator, below what every agent can read. */
export function NotesInMemory({ project, words, led }: Props) {
  const { data: notes, unknown } = useNotes(project.id);
  const [writing, setWriting] = useState(false);
  const mayChange = useMay("own");
  // The server gives them all at once.
  const fitting = notes?.filter((note) => hasWords(note, words)) ?? null;
  const all = fitting?.length ?? null;
  const soFar = useSoFar({ filter: words, all });
  const shown = fitting?.slice(0, soFar.most) ?? [];
  return (
    <Section
      title="Notes of the coordinator"
      mark={all !== null && all > 0 && <Count of={all} />}
      tools={
        notes !== null &&
        mayChange &&
        canChangeMemory(project) && (
          <Button
            small
            aria-expanded={writing}
            onClick={() => {
              setWriting(!writing);
            }}
          >
            Write a note
          </Button>
        )
      }
      led={led && notes !== null}
    >
      <p className="hint onpage">
        {mayChange
          ? "Only the coordinator and you read these. It keeps them for its later runs."
          : "No agent but the coordinator reads these. It keeps them for its later runs."}
      </p>
      {writing && (
        <Card title="A new note">
          <NoteForm
            project={project}
            close={() => {
              setWriting(false);
            }}
          />
        </Card>
      )}
      <Loading unknown={unknown}>{notes === null && "The notes are loading."}</Loading>
      {all !== null && all > 0 && (
        <LongList soFar={soFar} shown={shown.length} of={all}>
          <Unfolds label="Notes of the coordinator">
            {shown.map((note) => (
              <OneNote key={note.id} note={note} project={project} />
            ))}
          </Unfolds>
        </LongList>
      )}
      {notes !== null && all === 0 && (
        <None>{notes.length === 0 ? "None yet." : "No note fits."}</None>
      )}
    </Section>
  );
}

/** A mark around a word does not count. */
const AROUND = /^[.,;:!?"'`()[\]{}]+|[.,;:!?"'`()[\]{}]+$/g;

/** Say whether each word stands in a note, as the server looks for them in the entries. */
function hasWords({ text }: Point, words: string): boolean {
  const whole = text.toLowerCase();
  return words
    .toLowerCase()
    .split(/\s+/)
    .every((word) => whole.includes(word.replace(AROUND, "")));
}
