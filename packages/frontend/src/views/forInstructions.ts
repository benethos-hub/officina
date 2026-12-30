// Words of an entry on their way into the instructions of its project.

import { instructionsAddress } from "./address";

let given: { projectId: string; words: string } | null = null;

/** Go to the instructions of a project and offer the words there. */
export function giveToInstructions(projectId: string, words: string) {
  given = { projectId, words };
  window.location.hash = instructionsAddress(projectId);
}

/** The words that the instructions of a project were given, or null. */
export function givenToInstructions(projectId: string): string | null {
  return given?.projectId === projectId ? given.words : null;
}

export function forgetGiven() {
  given = null;
}
