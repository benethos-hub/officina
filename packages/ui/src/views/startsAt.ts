/** Say where a thread starts when no branch is named. */
export function startsAt(remote: string): string {
  return remote.trim() === ""
    ? "what is checked out"
    : "the branch that the remote names";
}

/** When a result that is taken moves that branch. */
export const MOVES_WHEN =
  "It works only while that branch is checked out nowhere, and it does nothing with a remote.";
