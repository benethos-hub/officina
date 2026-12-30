import type { Point } from "../api/types";
import { Chip } from "../blocks/Chip";

const GONE: Record<Exclude<Point["state"], "in_use">, string> = {
  offered: "offered",
  taken_back: "taken back",
  left_out: "left out",
  out_of_date: "out of date",
  blocked: "blocked",
};

/** What became of an entry that is not in use any more. Nothing for one that is. */
export function Gone({ state }: Pick<Point, "state">) {
  if (state === "in_use") return null;
  return <Chip look={state === "blocked" ? "bad" : "idle"}>{GONE[state]}</Chip>;
}
