import type { Project } from "../api/types";
import { Loading } from "../blocks/Loading";
import { Link } from "../blocks/Link";
import { BesideRow } from "../blocks/Page";
import { canChangeMemory } from "../live/memory";
import { useNotes } from "../live/notes";
import { useMay } from "./access";
import { entryAddress, notesAddress } from "./address";
import { showHidden } from "./hidden";
import { shortOf } from "./short";

/** The notes of the coordinator by their first lines. The page of the memory has them whole. */
export function Notes({ project }: { project: Project }) {
  const { data: notes, unknown } = useNotes(project.id);
  const isEmpty = notes?.length === 0;
  const mayWrite = useMay("own") && canChangeMemory(project);
  return (
    <section aria-label="Notes of the coordinator">
      <h2>Notes of the coordinator</h2>
      <Loading unknown={unknown} />
      {isEmpty && <p className="none">None yet.</p>}
      {notes?.map((note) => (
        <BesideRow
          key={note.id}
          href={entryAddress(project.id, note.id)}
          title={showHidden(shortOf(note.text))}
        />
      ))}
      {(!isEmpty || mayWrite) && (
        <p className="hint">
          <Link href={notesAddress(project.id)}>
            {isEmpty ? "Write one in the memory" : "All of them in the memory"}
          </Link>
        </p>
      )}
    </section>
  );
}
