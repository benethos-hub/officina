import type { Point } from "../api/types";
import { showHidden } from "./hidden";
import { KINDS } from "./kinds";
import { shortOf } from "./short";

/** A point in a few words, as in "Fact: The report has a chart." */
export function sayPoint({ kind, text }: Pick<Point, "kind" | "text">): string {
  return `${KINDS[kind].name}: ${showHidden(shortOf(text))}`;
}
