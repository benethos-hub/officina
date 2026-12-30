import type { Point, Project } from "../api/types";
import { Chip } from "../blocks/Chip";
import type { Look } from "../blocks/Chip";

const CHIPS: Record<Point["state"], [Look, string]> = {
  in_use: ["ok", "in use"],
  offered: ["idle", "offered"],
  left_out: ["idle", "left out"],
  out_of_date: ["idle", "out of date"],
  blocked: ["bad", "blocked"],
  taken_back: ["idle", "taken back"],
};

/** Whether a person has to decide on an entry. Nothing waits in an archived project. */
export function waitsForPerson(entry: Point, { archived_at: archived }: Project): boolean {
  return entry.state === "offered" && entry.for_person && archived == null;
}

interface Props {
  entry: Point;
  project: Project;
  /** What stands there for an entry in use, where the page is not that of the memory. */
  inUse?: string;
}

/** How an entry of a project stands, in a few words. */
export function EntryChip({ entry, project, inUse }: Props) {
  if (waitsForPerson(entry, project)) {
    return <Chip look="wait">{entry.question === null ? "waits for you" : "asks you"}</Chip>;
  }
  const [look, words] = CHIPS[entry.state];
  return <Chip look={look}>{entry.state === "in_use" ? (inUse ?? words) : words}</Chip>;
}
