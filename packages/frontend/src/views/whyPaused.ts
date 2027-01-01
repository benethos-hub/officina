// Why an agent is paused, for a person who need not know what an agent is.

import type { PauseReason } from "../api/types";

/** The reasons that a person has to put in order. */
export type ForPerson = Exclude<PauseReason, "provider_away">;

const WHY: Record<ForPerson, string> = {
  money: "The money for the model is used up.",
  key: "The key for the model was refused.",
  model: "The name of the model is not known, or the key may not use this model.",
};

const WHAT_HELPS: Record<ForPerson, string> = {
  money: "Raise the limit or add money, then let the work go on.",
  key: "Put the key in order, then let the work go on.",
  model: "Correct the name or allow the model for the key, then let the work go on.",
};

/** Say whether a pause has no end of its own. An older server names no reason. */
export function isForPerson(reason: PauseReason | null | undefined): reason is ForPerson {
  return reason != null && reason !== "provider_away";
}

export function sayWhy(reason: ForPerson): string {
  return WHY[reason];
}

export function sayWhatHelps(reason: ForPerson): string {
  return WHAT_HELPS[reason];
}
