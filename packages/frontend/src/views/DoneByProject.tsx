import type { Point, PointStep, Project } from "../api/types";
import { Fact } from "../blocks/Card";
import { Link } from "../blocks/Link";
import { entryAddress } from "./address";
import { waitsForPerson } from "./EntryChip";
import { showHidden } from "./hidden";
import { stepTo } from "./ofPoints";
import { usePersons } from "./persons";
import type { Persons } from "./persons";

interface Props {
  /** The point of the thread. */
  point: Point;
  /** What the project made from it. */
  entry: Point;
  project: Project;
}

/** What the project did with a point of a thread, and the way to the entry. */
export function DoneByProject({ point, entry, project }: Props) {
  const persons = usePersons();
  const waits = waitsForPerson(entry, project);
  const isReworded = entry.state === "in_use" && entry.text !== point.text;
  const reason = waits ? "" : (stepTo(entry)?.reason ?? "");
  return (
    <Fact name="In the project">
      {waits ? sayWaits(entry) : sayDone(entry, persons)}
      {isReworded ? ", in these words:" : "."}{" "}
      {isReworded && <p className="quoted">{showHidden(entry.text)}</p>}
      {reason !== "" && <p className="because">{showHidden(reason)}</p>}
      <Link href={entryAddress(project.id, entry.id)}>
        {waits ? "Decide" : "See it in the memory"}
      </Link>
    </Fact>
  );
}

function sayWaits({ question }: Point): string {
  return question === null
    ? "It waits for your decision"
    : "The coordinator is unsure and asks you";
}

const BY: Record<Exclude<PointStep["by"], "person">, string> = {
  agent: "An agent",
  coordinator: "The coordinator",
  server: "The server",
};

function sayWho(step: PointStep | undefined, { first }: Persons): string {
  if (step === undefined) return "Somebody";
  return step.by === "person" ? first(step.by_user) : BY[step.by];
}

function sayDone(entry: Point, persons: Persons): string {
  const step = stepTo(entry);
  const who = sayWho(step, persons);
  switch (entry.state) {
    case "in_use":
      return `${who} took it into the memory`;
    case "left_out":
      return `${who} left it out`;
    case "blocked":
      return `${who} blocked it`;
    case "out_of_date":
      if (step === undefined) return "A later run of this thread put it right";
      return step.what === "replaced"
        ? "Another entry took its place"
        : `${who} said that it does not hold any more`;
    default:
      return "Nobody has decided on it yet";
  }
}
