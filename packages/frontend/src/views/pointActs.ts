// What a coordinator did with the points of the memory in a run of the console.

import type { Event, Point } from "../api/types";
import { resultOf } from "../live/acts";
import { kindIn, numberIn, numbersIn, read, textIn } from "./given";

/** What it did with one point. */
export interface PointAct {
  did: "taken_in" | "marked" | "left_out" | "asked" | "out_of_date";
  /** The number of the point. One that it marked itself is a point of the coordinator. */
  number: number;
  /** The kind and the words that the coordinator gave it. */
  kind: Point["kind"] | null;
  text: string | null;
  /** Why it did that. Of what it asks a person, the question. */
  reason: string | null;
}

/** The server names the number of a new point in its answer. */
const MARKED = /^Point (\d+) is marked\./;

/**
 * Find what a coordinator did with points among the events of a run.
 *
 * What was refused changed nothing and is left out. Of several things that it did with
 * one point the last counts. A note for itself is no point for the memory.
 */
export function pointActsIn(events: Event[]): PointAct[] {
  const acts = new Map<number, PointAct>();
  const put = (number: number | null, act: Partial<PointAct> & Pick<PointAct, "did">) => {
    if (number === null) return;
    acts.delete(number);
    acts.set(number, { number, kind: null, text: null, reason: null, ...act });
  };
  for (const event of events) {
    if (event.kind !== "tool_called") continue;
    const given = read(event.data.arguments.text);
    const result = resultOf(event.position, event.data.call_id, events)?.data;
    if (given === null || result?.succeeded !== true) continue;
    const number = numberIn(given, "point");
    const text = textIn(given, "text");
    const reason = textIn(given, "reason");
    switch (event.data.tool) {
      case "take_in_point":
        put(number, { did: "taken_in", text, reason });
        break;
      case "leave_points":
        for (const one of numbersIn(given, "points")) {
          put(one, { did: "left_out", reason });
        }
        break;
      case "ask_about_point":
        put(number, { did: "asked", reason: textIn(given, "question") });
        break;
      case "mark_out_of_date":
        put(number, { did: "out_of_date", reason });
        break;
      case "mark_point": {
        const kind = kindIn(given);
        if (kind === "note") break;
        const [, own] = MARKED.exec(result.result.text) ?? [];
        put(own === undefined ? null : Number(own), { did: "marked", kind, text, reason });
        break;
      }
      case "change_point": {
        const own = number === null ? undefined : acts.get(number);
        if (own === undefined) break;
        put(number, { ...own, text: text ?? own.text, reason: reason ?? own.reason });
        break;
      }
      case "take_back_point":
        if (number !== null) acts.delete(number);
        break;
    }
  }
  return [...acts.values()];
}
