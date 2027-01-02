import type { Point, Project } from "../api/types";
import { None, Page, Section, Sheet } from "../blocks/Page";
import { PageHead } from "../blocks/PageHead";
import { Unfolds } from "../blocks/Unfold";
import { usePinnedCharacters } from "../live/memory";
import { isNote } from "../live/notes";
import { usePoint } from "../live/points";
import { usePointsWaiting } from "../live/waiting";
import { useMay } from "./access";
import { OVERVIEW, memoryAddress, projectAddress } from "./address";
import { EntryChip, waitsForPerson } from "./EntryChip";
import { LastAct } from "./LastAct";
import { MemoryEntry } from "./MemoryEntry";
import { isOfConsole } from "./ofPoints";
import { OneNote } from "./OneNote";
import { OnPoints } from "./OnPoints";
import { nameOf } from "./WaitingEntry";

interface Props {
  project: Project;
  number: number;
}

/**
 * The page of one entry or of one note, to which a link leads. It stays there whatever a
 * person does with it. In the lists of the memory it would go to another one, or away.
 */
export function OneEntry({ project, number }: Props) {
  const { data: point, unknown } = usePoint(number, project.id);
  const pinned = usePinnedCharacters(project.id);
  const isHere =
    point?.project_id === project.id && (point.level === "project" || isNote(point));
  const entry = isHere ? point : null;
  if (!unknown && (point === null || (isHere && pinned === null))) return null;
  const title = `${entry === null ? "Entry" : nameOfEntry(entry)} ${String(number)}`;
  return (
    <Page>
      <PageHead
        steps={[
          { label: "Overview", address: OVERVIEW },
          { label: project.name, address: projectAddress(project.id) },
          { label: "Memory", address: memoryAddress(project.id) },
          { label: title },
        ]}
        title={title}
        tabName={`${title} of ${project.name}`}
        within={project.id}
      >
        {entry !== null && <EntryChip entry={entry} project={project} />}
      </PageHead>
      <Sheet slim>
        <LastAct />
        <Section title={entry !== null && isNote(entry) ? "The note" : "The entry"} bare>
          {entry === null ? (
            <None>The memory of this project has no entry with this number.</None>
          ) : isNote(entry) ? (
            <KnownNote note={entry} project={project} />
          ) : (
            <Known entry={entry} project={project} pinned={pinned ?? 0} />
          )}
        </Section>
      </Sheet>
    </Page>
  );
}

/** What was taken in is an entry. Before that it is a point. */
function nameOfEntry(entry: Point): string {
  if (isNote(entry)) return "Note";
  return entry.state === "offered" || entry.state === "left_out" ? "Point" : "Entry";
}

function KnownNote({ note, project }: { note: Point; project: Project }) {
  const mayChange = useMay("own");
  const inUse = mayChange
    ? "Only the coordinator and you read it. It keeps it for its later runs."
    : "No agent but the coordinator reads it. It keeps it for its later runs.";
  return (
    <>
      <p className="hint onpage">
        {note.state === "in_use"
          ? inUse
          : "It was taken back. The coordinator does not get it any more."}
      </p>
      <Unfolds label="The note">
        <OneNote note={note} project={project} open />
      </Unfolds>
    </>
  );
}

interface KnownProps {
  entry: Point;
  project: Project;
  /** How many characters all pinned entries of the project take together. */
  pinned: number;
}

function Known({ entry, project, pinned }: KnownProps) {
  const mayDecide = useMay("own");
  const cards = usePointsWaiting(project.id).filter((one) =>
    one.points.some(({ id }) => id === entry.id),
  );
  if (mayDecide && waitsForPerson(entry, project)) {
    return cards.map((one) => <OnPoints key={nameOf(one)} question={one} inProject />);
  }
  return (
    <>
      <p className="hint onpage">{sayState(entry, project, mayDecide)}</p>
      <Unfolds label="The entry">
        <MemoryEntry entry={entry} project={project} pinned={pinned} open />
      </Unfolds>
    </>
  );
}

/** What it means for the agents that an entry stands as it does. */
function sayState(entry: Point, project: Project, mayDecide: boolean): string {
  const { state, pinned, found_by: who } = entry;
  switch (state) {
    case "in_use":
      return pinned
        ? "It goes along with every task. An agent gets it whole when it begins, if it reads the memory of the project."
        : "The agents of every thread can look it up. They find it by its words.";
    case "offered":
      if (project.archived_at != null) return "Nobody has decided on it.";
      return mayDecide
        ? "Nobody has decided on it yet. The coordinator does so in its next run, unless you do it before."
        : "Nobody has decided on it yet.";
    case "left_out":
      return who === null || isOfConsole(entry)
        ? "It was left out. No agent reads it."
        : "It was left out. Its own thread alone keeps it.";
    case "blocked":
      return "It was taken away from the agents. A new point that says the same, word for word, is blocked by itself.";
    default:
      return "It does not hold any more. No agent reads it.";
  }
}
