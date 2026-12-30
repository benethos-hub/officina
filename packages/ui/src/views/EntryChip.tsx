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

/** How an entry of a project stands, in a few words. */
export function EntryChip({ entry, project }: { entry: Point; project: Project }) {
  if (waitsForPerson(entry, project)) {
    return <Chip look="wait">{entry.question === null ? "waits for you" : "asks you"}</Chip>;
  }
  const [look, words] = CHIPS[entry.state];
  return <Chip look={look}>{words}</Chip>;
}
